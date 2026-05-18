# Перед запуском скрипта вам потребуется загрузить облачный образ (например, тот же Alpine Linux Cloud-Init qcow2) в хранилище Proxmox ISO/Templates или использовать уже имеющийся у вас шаблон.
# Отредактируйте параметры доступа к вашему серверу PVE в начале скрипта:
import os
import time
import subprocess
from proxmoxer import ProxmoxAPI

# --- НАСТРОЙКИ ПОДКЛЮЧЕНИЯ К PROXMOX ---
PVE_HOST = "192.168.1.100"
PVE_USER = "root@pam"
PVE_TOKEN_NAME = "dedup_bench"
PVE_TOKEN_VALUE = "your-api-token-value-here" # Или используйте password="your_password"
PVE_NODE = "pve"
STORAGE_NAME = "local" # Хранилище типа "Directory", где разрешен формат raw
BASE_TEMPLATE_ID = 9000 # ID шаблона (Template) Alpine/Ubuntu Linux на вашем PVE
# ---------------------------------------

OUTPUT_DIR = "./pve_bench_blocks"

VMS = {
    "pve_vm1_pure_duplicate": 1001,
    "pve_vm2_installed_packages": 1002,
    "pve_vm3_heavy_updates": 1003
}

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # Подключение к Proxmox VE API
    proxmox = ProxmoxAPI(
        PVE_HOST, 
        user=PVE_USER, 
        token_name=PVE_TOKEN_NAME, 
        token_value=PVE_TOKEN_VALUE, 
        verify_ssl=False
    )
    
    node = proxmox.nodes(PVE_NODE)
    
    print("--- Развертывание enterprise-стенда на Proxmox VE ---")
    
    for vm_name, vmid in VMS.items():
        print(f"\n[!] Создание {vm_name} (VMID: {vmid}) из шаблона {BASE_TEMPLATE_ID}...")
        
        # Удаляем старую ВМ, если осталась от прошлых тестов
        try:
            node.qemu(vmid).delete()
            time.sleep(2)
        except Exception:
            pass
            
        # Клонируем ВМ из базового шаблона
        node.qemu(BASE_TEMPLATE_ID).clone.create(
            newid=vmid,
            name=vm_name,
            full=1, # Полное клонирование, чтобы диски были независимыми
            storage=STORAGE_NAME,
            format="raw" # Явно требуем сырой секторный формат
        )
        
        # Запуск ВМ
        print(f"    Запуск ВМ {vmid}...")
        node.qemu(vmid).status.start.post()
        
    print("\n[+] Ожидание инициализации ОС и генерации трафика (45 секунд)...")
    # В промышленном контуре здесь ВМ конфигурируются через Cloud-Init.
    # Файловая система ext4/xfs инициализирует свои системные структуры, journals, uuid разделов
    time.sleep(45)
    
    print("\n[+] Остановка ВМ для синхронизации и фиксации блоков...")
    for vm_name, vmid in VMS.items():
        # Посылаем сигнал корректного выключения через ACPI (вызов команды shutdown)
        node.qemu(vmid).status.shutdown.post()
        
    # Ожидаем завершения работы всех машин
    for vm_name, vmid in VMS.items():
        while True:
            status = node.qemu(vmid).status.current.get()
            if status["status"] == "stopped":
                print(f"    Машина {vmid} успешно остановлена.")
                break
            time.sleep(2)
            
    print("\n[+] Копирование сырых RAW-дисков с сервера Proxmox...")
    for vm_name, vmid in VMS.items():
        # В стандартной разметке Proxmox для хранилища 'local' (Directory)
        # пути выглядят так: /var/lib/vz/images/VMID/vm-VMID-disk-0.raw
        remote_disk_path = f"/var/lib/vz/images/{vmid}/vm-{vmid}-disk-0.raw"
        dest_path = os.path.join(OUTPUT_DIR, f"{vm_name}_disk.raw")
        
        print(f"    Скачивание диска для {vm_name} по SCP...")
        # Скачиваем файл через scp (требуется настроенный SSH-доступ по ключам до PVE хоста)
        scp_cmd = f"scp {PVE_USER}@{PVE_HOST}:{remote_disk_path} {dest_path}"
        subprocess.run(scp_cmd, shell=True)
        
        if os.path.exists(dest_path):
            size_mb = os.path.getsize(dest_path) // (1024 * 1024)
            print(f"    [+] Сохранено: {dest_path} ({size_mb} MB)")
            
        # Удаляем ВМ из кластера PVE, чтобы освободить ресурсы сервера
        print(f"    Удаление временной ВМ {vmid} с сервера...")
        node.qemu(vmid).delete()

if __name__ == "__main__":
    main()
