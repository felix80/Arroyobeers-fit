"""Configure release signing for the generated Flutter Kotlin Gradle scaffold.
No key or password is written into the source tree.
"""
from pathlib import Path
import os

def configure(path):
    if not os.environ.get("ANDROID_KEYSTORE_PATH") or not os.environ.get("ANDROID_KEYSTORE_PASSWORD"):
        raise SystemExit("Faltan las credenciales privadas de firma.")
    if not Path(os.environ["ANDROID_KEYSTORE_PATH"]).is_file():
        raise SystemExit("No se encuentra el almacén de firma.")
    source=path.read_text()
    old='signingConfig = signingConfigs.getByName("debug")'
    if source.count(old)!=1 or source.count("    buildTypes {")!=1:
        raise SystemExit("Plantilla Gradle no reconocida; no se permite firmar con debug.")
    config='''    signingConfigs {
        create("clubRelease") {
            storeFile = file(System.getenv("ANDROID_KEYSTORE_PATH"))
            storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
            keyAlias = "arroyobeers-fit"
            keyPassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
        }
    }

'''
    path.write_text(source.replace("    buildTypes {",config+"    buildTypes {").replace(old,'signingConfig = signingConfigs.getByName("clubRelease")'))

if __name__=="__main__":
    configure(Path(__file__).parent/"android/app/build.gradle.kts")
