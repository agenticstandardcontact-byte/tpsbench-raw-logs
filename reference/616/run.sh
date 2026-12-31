#!/bin/bash
exec >/workspace/pod.log 2>&1
set -x
cd /workspace
export PATH=/usr/local/cuda/bin:$PATH
R=https://github.com/ggml-org/llama.cpp/releases/download/b12843
M=https://huggingface.co/TheBloke/Llama-2-7B-GGUF/resolve/main/llama-2-7b.Q4_0.gguf
echo start $(date -u +%FT%TZ) $(hostname)
mkdir -p lb
curl -sSL --retry 3 -o lb/lb.tgz $R/llama-b12843-bin-ubuntu-cuda-12.8-x64.tar.gz
curl -sSL --retry 3 -o lb/cu.tgz $R/cudart-llama-b12843-bin-ubuntu-cuda-12.8-x64.tar.gz
curl -sSL --retry 3 -o m.gguf $M
tar xzf lb/lb.tgz -C lb
tar xzf lb/cu.tgz -C lb
LB=$(find /workspace/lb -name llama-bench -type f | head -1)
find /workspace/lb -name '*.so*' -exec chmod +x {} +
chmod +x "$LB"
# The cudart tarball extracts to its own directory; libggml-cuda.so needs the
# CUDA runtime/Blas libs on the loader path or the CUDA backend silently fails
# to load and llama-bench runs on CPU only (backends "CPU", gpu_info "").
CU=$(dirname "$(find /workspace/lb -name 'libcudart.so.12' | head -1)")
export LD_LIBRARY_PATH="$CU:$(dirname "$LB"):$LD_LIBRARY_PATH"
nvidia-smi > gpu.txt 2>&1
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv >> gpu.txt 2>&1
"$LB" --version > ver.txt 2>&1
grep -q 'loaded CUDA backend' ver.txt || { echo NO-CUDA-BACKEND > DONE.fail; }
sha256sum m.gguf > model.sha256 2>&1
bench(){ out=$1; shift; for a in "$@"; do "$LB" -m m.gguf -p 512 -n 128 -ngl 99 -r 5 $a -o json > $out 2> $out.err; if grep -q avg_ts $out && grep -q '"backends": "CUDA"' $out && grep -q '"gpu_info": "NVIDIA' $out; then echo "USED [$a]" > $out.cmd; return 0; fi; done; echo FAILED > $out.cmd; }
bench fa_on.json "-fa on" "-fa 1" "-fa"
bench fa_off.json "-fa off" "-fa 0" ""
if grep -q FAILED fa_on.json.cmd || grep -q FAILED fa_off.json.cmd || [ -f DONE.fail ]; then echo FAILED > DONE; else echo ok $(date -u +%FT%TZ) > DONE; fi
sleep 2700
K=$(tr '\0' '\n' </proc/1/environ | grep ^RUNPOD_API_KEY= | cut -d= -f2-)
P=$(tr '\0' '\n' </proc/1/environ | grep ^RUNPOD_POD_ID= | cut -d= -f2-)
[ -n "$P" ] && curl -s -m 30 -H "Authorization: Bearer $K" -H "Content-Type: application/json" -d "{\"query\":\"mutation{podTerminate(input:{podId:\\\"$P\\\"})}\"}" https://api.runpod.io/graphql
