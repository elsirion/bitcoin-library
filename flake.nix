{
  description = "bitcoin-library docs validation shell";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-25.05";
  };

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      pythonEnv = pkgs.python312.withPackages (ps: [
        ps.pycryptodome
      ]);
    in {
      devShells.${system}.default = pkgs.mkShell {
        packages = [ pythonEnv ];

        shellHook = ''
          echo "Python test environment ready."
          echo "Run: python3 -m unittest tests/test_ntag424_vectors.py -v"
        '';
      };
    };
}
