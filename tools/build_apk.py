#!/usr/bin/env python3
"""Build the Android app (dist/ControlYourCompany-Android.apk).

No Gradle: the Android SDK build tools are called directly.

Needs:
  ANDROID_HOME          Android SDK with build-tools and platforms;android-34
  PYODIDE_DIR           folder with pyodide.js, pyodide.asm.js, pyodide.asm.wasm,
                        python_stdlib.zip and pyodide-lock.json (npm package "pyodide")
  Signing (optional, a temporary debug key is made otherwise):
  ANDROID_KEYSTORE      path to a keystore, ANDROID_KEYSTORE_PASS, ANDROID_KEY_ALIAS
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AND = os.path.join(ROOT, "android")
PYODIDE_FILES = ["pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]


def run(*args):
    print("+", " ".join(os.path.basename(a) if i == 0 else a for i, a in enumerate(args)))
    subprocess.run(args, check=True)


def tool(sdk, name):
    dirs = sorted(glob.glob(os.path.join(sdk, "build-tools", "*")), key=lambda d: [int(x) if x.isdigit() else 0 for x in os.path.basename(d).replace("-", ".").split(".")])
    for d in reversed(dirs):
        for cand in (name, name + ".bat", name + ".exe"):
            p = os.path.join(d, cand)
            if os.path.exists(p):
                return p
    sys.exit("Android build tool %s not found in %s" % (name, sdk))


def version_code(v):
    parts = [int(x) for x in (v.split(".") + ["0", "0"])[:3]]
    return parts[0] * 10000 + parts[1] * 100 + parts[2]


def main():
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or sys.exit("Set ANDROID_HOME")
    pyo = os.environ.get("PYODIDE_DIR") or sys.exit("Set PYODIDE_DIR")
    jar = os.path.join(sdk, "platforms", "android-34", "android.jar")
    if not os.path.exists(jar):
        sys.exit("platforms;android-34 is not installed in " + sdk)
    version = open(os.path.join(ROOT, "game", "VERSION")).read().strip()
    out_dir = os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "ControlYourCompany-Android.apk")

    with tempfile.TemporaryDirectory() as tmp:
        assets = os.path.join(tmp, "assets")
        # the game: VERSION, the Python package and the window
        g = os.path.join(assets, "game")
        os.makedirs(os.path.join(g, "cyc"))
        shutil.copy(os.path.join(ROOT, "game", "VERSION"), g)
        for f in glob.glob(os.path.join(ROOT, "game", "cyc", "*.py")):
            shutil.copy(f, os.path.join(g, "cyc"))
        shutil.copytree(os.path.join(ROOT, "game", "web"), os.path.join(g, "web"))
        # Python for the browser
        os.makedirs(os.path.join(assets, "pyodide"))
        for f in PYODIDE_FILES:
            shutil.copy(os.path.join(pyo, f), os.path.join(assets, "pyodide"))
        shutil.copy(os.path.join(AND, "app.json"), assets)

        # resources and manifest
        flat = os.path.join(tmp, "res.zip")
        run(tool(sdk, "aapt2"), "compile", "--dir", os.path.join(AND, "res"), "-o", flat)
        base = os.path.join(tmp, "base.apk")
        run(tool(sdk, "aapt2"), "link", "-o", base, "-I", jar, "--manifest", os.path.join(AND, "AndroidManifest.xml"),
            "-A", assets, "--min-sdk-version", "24", "--target-sdk-version", "34",
            "--version-code", str(version_code(version)), "--version-name", version, "-0", "wasm", "-0", "zip", flat)

        # code
        classes = os.path.join(tmp, "classes")
        os.makedirs(classes)
        srcs = glob.glob(os.path.join(AND, "src", "**", "*.java"), recursive=True)
        run("javac", "--release", "8", "-encoding", "UTF-8", "-nowarn", "-classpath", jar, "-d", classes, *srcs)
        dex = os.path.join(tmp, "dex")
        os.makedirs(dex)
        cls = glob.glob(os.path.join(classes, "**", "*.class"), recursive=True)
        run(tool(sdk, "d8"), "--release", "--min-api", "24", "--lib", jar, "--output", dex, *cls)
        with zipfile.ZipFile(base, "a") as z:
            z.write(os.path.join(dex, "classes.dex"), "classes.dex")

        aligned = os.path.join(tmp, "aligned.apk")
        run(tool(sdk, "zipalign"), "-f", "-p", "4", base, aligned)

        ks = os.environ.get("ANDROID_KEYSTORE")
        pw = os.environ.get("ANDROID_KEYSTORE_PASS", "android")
        alias = os.environ.get("ANDROID_KEY_ALIAS", "cyc")
        if not ks:
            print("No ANDROID_KEYSTORE: signing with a temporary key (fine for testing; such an APK cannot update one signed with the real key).")
            ks = os.path.join(tmp, "debug.jks")
            run("keytool", "-genkeypair", "-keystore", ks, "-storepass", pw, "-keypass", pw, "-alias", alias,
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=Control your Company test")
        run(tool(sdk, "apksigner"), "sign", "--ks", ks, "--ks-pass", "pass:" + pw, "--ks-key-alias", alias,
            "--key-pass", "pass:" + pw, "--out", out, aligned)
    run(tool(sdk, "apksigner"), "verify", out)
    print("Built %s (%.1f MB), version %s" % (out, os.path.getsize(out) / 1e6, version))


if __name__ == "__main__":
    main()
