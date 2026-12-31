#!/bin/bash
exec >/workspace/pod.log 2>&1
set -x
cd /workspace
export PATH=/usr/local/cuda/bin:$PATH
R=https://github.com/ggml-org/llama.cpp/releases/download/b12843
echo start $(date -u +%FT%TZ) $(hostname)
mkdir -p lb
curl -sSL --retry 3 -o lb/lb.tgz $R/llama-b12843-bin-ubuntu-cuda-12.8-x64.tar.gz
curl -sSL --retry 3 -o lb/cu.tgz $R/cudart-llama-b12843-bin-ubuntu-cuda-12.8-x64.tar.gz
tar xzf lb/lb.tgz -C lb
tar xzf lb/cu.tgz -C lb
LB=$(find /workspace/lb -name llama-bench -type f | head -1)
find /workspace/lb -name '*.so*' -exec chmod +x {} +
chmod +x "$LB"
CU=$(dirname "$(find /workspace/lb -name 'libcudart.so.12' | head -1)")
export LD_LIBRARY_PATH="$CU:$(dirname "$LB"):$LD_LIBRARY_PATH"
nvidia-smi > gpu.txt 2>&1
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv >> gpu.txt 2>&1
"$LB" --version > ver.txt 2>&1
grep -q 'loaded CUDA backend' ver.txt || echo NO-CUDA-BACKEND > DONE.fail
FAIL=0
IFS=';' read -ra ENTRIES <<< "$MODELS"
for e in "${ENTRIES[@]}"; do
  IFS='|' read -r slug sha url <<< "$e"
  mkdir -p "$slug"
  curl -sSL --retry 3 -o "$slug/m.gguf" "$url"
  echo "$sha  $slug/m.gguf" | sha256sum -c - > "$slug/sha.ok" 2>&1 || { echo FAILED-SHA > "$slug/DONE"; FAIL=1; rm -f "$slug/m.gguf"; continue; }
  for fa in on off; do
    if [ "$fa" = on ]; then set -- "-fa on" "-fa 1" "-fa"; else set -- "-fa off" "-fa 0" ""; fi
    ok=0
    for a in "$@"; do
      "$LB" -m "$slug/m.gguf" -p 512 -n 128 -ngl 99 -r 5 $a -o json > "$slug/fa_$fa.json" 2> "$slug/fa_$fa.err"
      if grep -q avg_ts "$slug/fa_$fa.json" && grep -q '"backends": "CUDA"' "$slug/fa_$fa.json" && grep -q '"gpu_info": "NVIDIA' "$slug/fa_$fa.json"; then echo "USED [$a]" > "$slug/fa_$fa.cmd"; ok=1; break; fi
    done
    [ $ok = 1 ] || { echo FAILED > "$slug/fa_$fa.cmd"; FAIL=1; }
  done
  rm -f "$slug/m.gguf"
done
if [ $FAIL = 0 ] && [ ! -f DONE.fail ]; then echo ok $(date -u +%FT%TZ) > DONE; else echo FAILED > DONE; fi
sleep 2700