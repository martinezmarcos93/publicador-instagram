#!/usr/bin/env bash
# Atajo: bash publicador.sh <comando>   (lista completa: bash publicador.sh --help)
cd "$(dirname "$(readlink -f "$0")")" && PYTHONPATH=src PYTHONUNBUFFERED=1 exec python3 -m publicador "$@"
