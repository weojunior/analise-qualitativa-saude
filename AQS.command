#!/bin/zsh
# Abre o AQS com duplo clique. A pasta do programa sai do próprio caminho.

pasta="${0:A:h}"
config="${AQS_CONFIG:-$HOME/.config/aqs/interface.json}"

esperar_e_sair() {
  print ""
  print "Aperte qualquer tecla para fechar."
  read -rsk1
  exit 1
}

cd "$pasta" || { print "Não consegui abrir a pasta $pasta."; esperar_e_sair; }

python="$pasta/.venv/bin/python"
if [[ ! -x "$python" ]]; then
  python="$(/usr/bin/plutil -extract python raw -o - "$config" 2>/dev/null)" || python=""
fi

if [[ -z "$python" || ! -x "$python" ]]; then
  print "O AQS não achou o Python com os pacotes dele."
  print ""
  print "Procurei em:"
  print "  $pasta/.venv/bin/python"
  print "  chave \"python\" de $config"
  print ""
  print "Se você já roda o AQS pelo Terminal, abra uma vez com o mesmo Python:"
  print "  <python> ${(q)pasta}/run_interface.py"
  print "Depois disso, o duplo clique funciona."
  print ""
  print "Para criar o ambiente, cole no Terminal, uma linha por vez:"
  print "  cd ${(q)pasta}"
  print "  python3 -m venv .venv"
  print "  .venv/bin/python -m pip install -r requirements.txt"
  esperar_e_sair
fi

print "AQS, análise qualitativa em saúde"
print ""
"$python" "$pasta/run_interface.py" "$@" || esperar_e_sair
