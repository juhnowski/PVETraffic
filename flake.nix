{
  description = "Стенд для автоматизации и сбора RAW-дисков ВМ с сервера Proxmox VE";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux"; # Измените на aarch64-linux или darwin при необходимости
      pkgs = import nixpkgs { inherit system; };
      pythonEnv = pkgs.python3.withPackages (ps: [
        ps.proxmoxer
        ps.requests
      ]);
    in
    {
      devShells.${system}.default = pkgs.mkShell {
        buildInputs = [
          pythonEnv
          pkgs.openssh # Нужен для скачивания raw-дисков с Proxmox через scp
        ];

        shellHook = ''
          export PVE_BENCH_DIR="$PWD/pve_bench_blocks"
          mkdir -p "$PVE_BENCH_DIR"

          echo "--------------------------------------------------------"
          echo " Доступные команды Proxmox-стенда:"
          echo "   run-pve-bench - Запустить создание ВМ на PVE и собрать диски"
          echo "--------------------------------------------------------"

          alias run-pve-bench="python collect_pve_blocks.py"
        '';
      };
    };
}
