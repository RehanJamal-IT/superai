"""
Copy only the AI models SuperAI needs (from your Ollama models folder) into the installer payload.
Usage: python pack_models.py <source_models_dir> <target_dir> model1 model2 ...
Ollama layout: manifests/registry.ollama.ai/library/<name>/<tag>  +  blobs/sha256-<hash>
"""
import json
import os
import shutil
import sys


def manifest_path(root, model):
    name, _, tag = model.partition(":")
    tag = tag or "latest"
    if "/" in name:                                   # e.g. user/model
        ns, name = name.split("/", 1)
    else:
        ns = "library"
    return os.path.join(root, "manifests", "registry.ollama.ai", ns, name, tag)


def main():
    src, dst, models = sys.argv[1], sys.argv[2], [m for m in sys.argv[3:] if m.strip()]
    total, missing = 0, []
    for m in models:
        mp = manifest_path(src, m)
        if not os.path.exists(mp):
            missing.append(m)
            continue
        man = json.load(open(mp, encoding="utf-8"))
        digests = [man["config"]["digest"]] + [layer["digest"] for layer in man.get("layers", [])]
        out_man = manifest_path(dst, m)
        os.makedirs(os.path.dirname(out_man), exist_ok=True)
        shutil.copy2(mp, out_man)
        for d in digests:
            fn = d.replace(":", "-")
            s = os.path.join(src, "blobs", fn)
            t = os.path.join(dst, "blobs", fn)
            os.makedirs(os.path.dirname(t), exist_ok=True)
            if os.path.exists(t) and os.path.getsize(t) == os.path.getsize(s):
                continue
            print(f"  copying {m}: {fn[:20]}... {os.path.getsize(s) / 1e9:.2f} GB", flush=True)
            shutil.copy2(s, t)
            total += os.path.getsize(s)
        print(f"OK  {m}")
    if missing:
        print("MISSING (run 'ollama pull <name>' first):", ", ".join(missing))
        sys.exit(2)
    print(f"Models packed: {total / 1e9:.1f} GB copied")


if __name__ == "__main__":
    main()
