"""Build dist/Clicker.apk: the Clicker phone app for Android.

Needs Android build tools already on this PC (Android Studio, or ANDROID_HOME set).
Run: python make_apk.py
"""

import glob
import io
import os
import shutil
import subprocess
import sys
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
ANDROID = os.path.join(BASE, "android")


def find_sdk():
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        path = os.environ.get(env)
        if path and os.path.isdir(path):
            return path
    local = os.environ.get("LOCALAPPDATA", "")
    for cand in (os.path.join(local, "Android", "Sdk"), r"C:\Android\Sdk",
                 os.path.join(os.path.expanduser("~"), "AppData", "Local", "Android", "Sdk")):
        if os.path.isdir(cand):
            return cand
    return None


def find_jdk():
    cands = []
    if os.environ.get("JAVA_HOME"):
        cands.append(os.environ["JAVA_HOME"])
    cands.append(r"C:\Program Files\Android\Android Studio\jbr")
    cands.append(r"C:\Program Files\Java")
    for cand in cands:
        if cand and os.path.isfile(os.path.join(cand, "bin", "javac.exe")):
            return cand
    found = shutil.which("javac")
    if found:
        return os.path.dirname(os.path.dirname(found))
    return None


def pick_dir(parent, need):
    if not os.path.isdir(parent):
        return None
    for name in sorted(os.listdir(parent), reverse=True):
        path = os.path.join(parent, name)
        if all(os.path.isfile(os.path.join(path, item)) for item in need):
            return path
    return None


def make_icon(res_dir):
    from PIL import Image
    from clicker import phone

    os.makedirs(os.path.join(res_dir, "drawable"), exist_ok=True)
    icon = Image.open(io.BytesIO(phone.icon_png(192))).convert("RGBA")
    icon.save(os.path.join(res_dir, "drawable", "ic_launcher.png"))


def run(cmd, env, label):
    print("->", label)
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        print("FAILED:", label)
        print((result.stdout or "")[-1500:])
        print((result.stderr or "")[-1500:])
        raise SystemExit(result.returncode)
    return result


def main():
    sdk = find_sdk()
    if not sdk:
        print("Android SDK not found. Install Android Studio or set ANDROID_HOME.")
        return 1
    build_tools = pick_dir(os.path.join(sdk, "build-tools"), ("aapt2.exe", "zipalign.exe", "apksigner.bat", "d8.bat"))
    platform = pick_dir(os.path.join(sdk, "platforms"), ("android.jar",))
    jdk = find_jdk()
    if not build_tools or not platform or not jdk:
        print("Missing tools. SDK=%s build-tools=%s platform=%s jdk=%s" % (sdk, build_tools, platform, jdk))
        return 1
    android_jar = os.path.join(platform, "android.jar")
    aapt2 = os.path.join(build_tools, "aapt2.exe")
    d8 = os.path.join(build_tools, "d8.bat")
    zipalign = os.path.join(build_tools, "zipalign.exe")
    apksigner = os.path.join(build_tools, "apksigner.bat")
    env = dict(os.environ)
    env["JAVA_HOME"] = jdk
    env["PATH"] = os.path.join(jdk, "bin") + os.pathsep + env.get("PATH", "")

    res_dir = os.path.join(ANDROID, "res")
    make_icon(res_dir)

    build = os.path.join(ANDROID, "build")
    shutil.rmtree(build, ignore_errors=True)
    os.makedirs(build, exist_ok=True)
    res_zip = os.path.join(build, "res.zip")
    run([aapt2, "compile", "--dir", res_dir, "-o", res_zip], env, "compile resources")

    unsigned = os.path.join(build, "unsigned.apk")
    gen = os.path.join(build, "gen")
    assets = os.path.join(ANDROID, "assets")
    manifest = os.path.join(ANDROID, "AndroidManifest.xml")
    run([aapt2, "link", "-I", android_jar, "--manifest", manifest, "-A", assets,
         "--java", gen, "-o", unsigned, res_zip], env, "link resources and manifest")

    java_src = glob.glob(os.path.join(ANDROID, "java", "**", "*.java"), recursive=True)
    java_src += glob.glob(os.path.join(gen, "**", "*.java"), recursive=True)
    classes = os.path.join(build, "classes")
    os.makedirs(classes, exist_ok=True)
    run([os.path.join(jdk, "bin", "javac.exe"), "-encoding", "UTF-8", "--release", "11",
         "-classpath", android_jar, "-d", classes] + java_src, env, "compile Java")

    class_files = glob.glob(os.path.join(classes, "**", "*.class"), recursive=True)
    dex_dir = os.path.join(build, "dex")
    os.makedirs(dex_dir, exist_ok=True)
    run([d8, "--lib", android_jar, "--min-api", "26", "--output", dex_dir] + class_files, env, "make classes.dex")

    dex = os.path.join(dex_dir, "classes.dex")
    with zipfile.ZipFile(unsigned, "a", zipfile.ZIP_DEFLATED) as apk:
        apk.write(dex, "classes.dex")

    aligned = os.path.join(build, "aligned.apk")
    run([zipalign, "-f", "4", unsigned, aligned], env, "align apk")

    keystore = os.path.join(ANDROID, "clicker.keystore")
    if not os.path.isfile(keystore):
        run([os.path.join(jdk, "bin", "keytool.exe"), "-genkeypair", "-keystore", keystore,
             "-alias", "clicker", "-storepass", "android", "-keypass", "android",
             "-dname", "CN=Clicker, O=Clicker", "-keyalg", "RSA", "-keysize", "2048",
             "-validity", "10000"], env, "make signing key")

    os.makedirs(os.path.join(BASE, "dist"), exist_ok=True)
    final = os.path.join(BASE, "dist", "Clicker.apk")
    run([apksigner, "sign", "--ks", keystore, "--ks-pass", "pass:android", "--key-pass", "pass:android",
         "--out", final, aligned], env, "sign apk")
    run([apksigner, "verify", "--print-certs", final], env, "verify apk")
    print("Done: %s (%.1f MB)" % (final, os.path.getsize(final) / 1048576.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
