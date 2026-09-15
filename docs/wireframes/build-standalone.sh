#!/bin/sh
# Regenerates index.html (openable directly in a browser) from the artifact source file.
# The artifact source has no <!doctype>/<html>/<head>/<body> because the Artifact host adds them.
{
  printf '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
  printf '<meta name="viewport" content="width=device-width,initial-scale=1">'
  printf '<style>:root{color-scheme:light dark}body{margin:0}img{max-width:100%%}[hidden]{display:none!important}</style>'
  printf '</head><body>\n'
  cat campustrade-wireframes.html
  printf '\n</body></html>\n'
} > index.html
echo "index.html rebuilt"
