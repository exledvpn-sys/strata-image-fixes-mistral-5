# Strata image fixes for Mistral 5 Nano

Two source patches for the NemoChonk NCX server. They fix image markers in conversations with tool calls and let follow-up requests reuse earlier vision and prompt work.

Tested against [Strata commit `1503ce9`](https://github.com/Niko1221/Strata/commit/1503ce9f3b2b175c7b1feb74c1f2dd5cf58656e2) with Strata Terminal 0.2.35 and engine 0.1.85 on Linux. The target was Mistral 5 Nano 95B-A7B Preview on an RTX 5080 with CPU vision.

## Changes

| Patch | What it fixes |
| --- | --- |
| [01-image-markers.patch](patches/01-image-markers.patch) | Keeps the images in tool results and replayed conversations in order. Preserves literal text, keeps base64 out of the prompt and expands each image marker to the grid the encoder expects. |
| [02-vision-cache.patch](patches/02-vision-cache.patch) | Reuses CPU image embeddings and matching prompt checkpoints. Compares normalized pixels and dimensions so swapping two same-sized QR codes invalidates the affected prefix. |

The second patch uses the existing `--prefix-cache 1` setting. It keeps up to 256 entries and 512 MiB of embedding buffers in host RAM per model process. Each request still decodes and hashes the pictures. The model sees its original token IDs. Separate comparison keys track picture identity and order. A checkpoint inside an image skips exactly the rows already processed.

A new picture still needs encoding. Changing an earlier turn, switching conversations, evicting an entry or reloading the engine can require another prefill. Use `--prefix-cache 0` to disable reuse.

## Apply to a fresh checkout

Run these commands from the root of this fixes repository. Use a separate directory for Strata.

```bash
fixes="$PWD"
git clone https://github.com/Niko1221/Strata.git ../Strata-mistral-5
cd ../Strata-mistral-5
git switch --detach 1503ce9f3b2b175c7b1feb74c1f2dd5cf58656e2
git apply --check --whitespace=error "$fixes"/patches/*.patch
git apply --whitespace=error "$fixes"/patches/*.patch
```

## Test and build

Stay in the patched Strata checkout. The included tests use Python 3.12, Strata's terminal dependencies, a C++17 compiler and OpenSSL development headers with libcrypto. They run without a model or GPU.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r terminal/requirements.txt
"$fixes"/test.sh "$PWD"
```

For the CUDA build, the tested system used CUDA 13.5 and `120a` for the RTX 5080. Select the architecture for your own GPU. Run the native unit tests with GPU memory available.

```bash
cmake -S engine/src/nemochonk -B build-ncx \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=120a \
  -DNEMOCHONK_VERSION=0.1.85
cmake --build build-ncx -j 8 --target ncx nc_unit_test
./build-ncx/nc_unit_test
```

Use the patched Python server with the new `build-ncx/ncx` executable. Point your existing launch configuration at that executable and restart the model when idle. Keep a copy of your current engine. If your build includes other changes such as Q8 KV storage for a larger context, preserve those changes before replacing the engine. These patches leave the upstream KV format and context settings alone.

## Check reuse on a running server

1. In an idle session with vision and prefix caching enabled, send a Responses API request containing a tool image. Record `usage.input_tokens` and `usage.input_tokens_details.cached_tokens`.
2. Repeat it verbatim. For a normal prompt longer than 16 tokens, expect reuse of all but the last token. The engine processes the final token to produce fresh logits.
3. Append a question without changing the history. Check that most or all of the earlier prompt is reused.
4. Replace the first picture with a different one of the same dimensions. Reuse must stop before the changed picture. With a short prefix this can mean zero cached tokens.

To undo the changes in the checkout, run `git apply --reverse --check "$fixes"/patches/*.patch`, then `git apply --reverse "$fixes"/patches/*.patch`. Restore your saved engine if you deployed the new build.

## License

The patches include code from [Strata](https://github.com/Niko1221/Strata). See the [MIT license](LICENSE).
