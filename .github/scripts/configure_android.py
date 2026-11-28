from pathlib import Path
import re
import statistics

from PIL import Image, ImageChops, ImageStat

root = Path("android/app/src/main")
manifest = root / "AndroidManifest.xml"

if not manifest.exists():
    raise SystemExit("AndroidManifest.xml bulunamadı")

xml = manifest.read_text(encoding="utf-8")

# Telefonda görünen uygulama adı
if re.search(r'<application\b[^>]*\bandroid:label=', xml):
    xml = re.sub(
        r'(<application\b[^>]*\bandroid:label=")[^"]*(")',
        r'\1Karadağ Ortaokulu\2',
        xml,
        count=1
    )
else:
    xml = re.sub(
        r'(<application\b)',
        r'\1 android:label="Karadağ Ortaokulu"',
        xml,
        count=1
    )

permissions = [
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.RECEIVE_BOOT_COMPLETED",
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
    "android.permission.SCHEDULE_EXACT_ALARM",
]

for name in permissions:
    if name not in xml:
        xml = xml.replace(
            "<application",
            f'    <uses-permission android:name="{name}" />\n    <application',
            1
        )

receiver_block = """
        <receiver android:name="com.dexterous.flutterlocalnotifications.ScheduledNotificationReceiver" android:exported="false" />
        <receiver android:name="com.dexterous.flutterlocalnotifications.ScheduledNotificationBootReceiver" android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
                <action android:name="android.intent.action.QUICKBOOT_POWERON" />
                <action android:name="com.htc.intent.action.QUICKBOOT_POWERON" />
            </intent-filter>
        </receiver>
        <receiver android:name=".SchoolDayAlarmReceiver" android:exported="false" />
        <receiver android:name=".SchoolDayBootReceiver" android:enabled="true" android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>
        <service android:name=".SchoolDayNotificationService" android:exported="false" android:stopWithTask="false" android:foregroundServiceType="specialUse">
            <property android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE" android:value="School timetable persistent reminder during school hours" />
        </service>
"""

if "SchoolDayAlarmReceiver" not in xml:
    xml = xml.replace(
        "</application>",
        receiver_block + "\n    </application>",
        1
    )

manifest.write_text(xml, encoding="utf-8")

# Android Kotlin kaynak klasörü
package_dir = (
    root / "kotlin" / "tr" / "k12" / "karadag" /
    "karadag_ortaokulu"
)
package_dir.mkdir(parents=True, exist_ok=True)

# Okul ambleminden cyan bildirim simgesi üret
emblem_path = Path("assets/images/karadag_ortaokulu_amblem(1).png")

if not emblem_path.exists():
    raise SystemExit(f"Okul amblemi bulunamadı: {emblem_path}")

with Image.open(emblem_path) as source:
    original = source.convert("RGBA")

    alpha = original.getchannel("A")

    # Amblem şeffaf alan içeriyorsa mevcut şeffaflık şeklini koru.
    if alpha.getextrema()[0] < 250:
        mask = alpha
    else:
        # Arka plan opaksa köşe renklerinden arka planı belirle.
        rgb = original.convert("RGB")
        width, height = rgb.size
        corner_size = max(1, min(width, height) // 20)

        corners = [
            rgb.crop((0, 0, corner_size, corner_size)),
            rgb.crop((width - corner_size, 0, width, corner_size)),
            rgb.crop((0, height - corner_size, corner_size, height)),
            rgb.crop((
                width - corner_size,
                height - corner_size,
                width,
                height
            )),
        ]

        corner_medians = [
            ImageStat.Stat(corner).median for corner in corners
        ]

        background_color = tuple(
            int(statistics.median(
                [corner[channel] for corner in corner_medians]
            ))
            for channel in range(3)
        )

        background = Image.new("RGB", rgb.size, background_color)
        difference = ImageChops.difference(rgb, background).convert("L")

        # Kenar yumuşatmasını koruyarak arka planı şeffaflaştır.
        mask = difference.point(
            lambda value: max(
                0,
                min(255, int((value - 18) * 255 / 55))
            )
        )

    bounds = mask.getbbox()

    if bounds is None:
        raise SystemExit("Amblemden bildirim simgesi şekli çıkarılamadı")

    mask = mask.crop(bounds)
    mask.thumbnail((76, 76), Image.Resampling.LANCZOS)

    # 96x96 şeffaf zemin üzerinde cyan amblem silüeti.
    canvas = Image.new("L", (96, 96), 0)

    x = (96 - mask.width) // 2
    y = (96 - mask.height) // 2

    canvas.paste(mask, (x, y))

    notification_image = Image.new(
        "RGBA",
        (96, 96),
        (0, 188, 212, 0)
    )
    notification_image.putalpha(canvas)

    drawable_nodpi = root / "res" / "drawable-nodpi"
    drawable_nodpi.mkdir(parents=True, exist_ok=True)

    notification_image.save(
        drawable_nodpi / "ic_notification.png"
    )

# Önceki üçgen simge dosyasını kaldır.
old_icon = root / "res" / "drawable" / "ic_notification.xml"
if old_icon.exists():
    old_icon.unlink()

# Kotlin dosyalarını projeye aktar
source_dir = Path("android_src")

for filename in [
    "MainActivity.kt",
    "PersistentSchoolNotification.kt"
]:
    source = source_dir / filename

    if not source.exists():
        raise SystemExit(f"{filename} bulunamadı")

    (package_dir / filename).write_text(
        source.read_text(encoding="utf-8"),
        encoding="utf-8"
    )

# Android Gradle ayarları
kts = Path("android/app/build.gradle.kts")
groovy = Path("android/app/build.gradle")

if kts.exists():
    gradle = kts.read_text(encoding="utf-8")

    if "isCoreLibraryDesugaringEnabled = true" not in gradle:
        gradle = re.sub(
            r"(compileOptions\s*\{)",
            r"\1\n        isCoreLibraryDesugaringEnabled = true",
            gradle,
            count=1
        )

    if "desugar_jdk_libs:2.1.4" not in gradle:
        if re.search(r"dependencies\s*\{", gradle):
            gradle = re.sub(
                r"(dependencies\s*\{)",
                r'\1\n    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")',
                gradle,
                count=1
            )
        else:
            gradle += """
dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}
"""

    kts.write_text(gradle, encoding="utf-8")

elif groovy.exists():
    gradle = groovy.read_text(encoding="utf-8")

    if "coreLibraryDesugaringEnabled true" not in gradle:
        gradle = re.sub(
            r"(compileOptions\s*\{)",
            r"\1\n        coreLibraryDesugaringEnabled true",
            gradle,
            count=1
        )

    if "desugar_jdk_libs:2.1.4" not in gradle:
        if re.search(r"dependencies\s*\{", gradle):
            gradle = re.sub(
                r"(dependencies\s*\{)",
                r'\1\n    coreLibraryDesugaring "com.android.tools:desugar_jdk_libs:2.1.4"',
                gradle,
                count=1
            )
        else:
            gradle += """
dependencies {
    coreLibraryDesugaring "com.android.tools:desugar_jdk_libs:2.1.4"
}
"""

    groovy.write_text(gradle, encoding="utf-8")

else:
    raise SystemExit("Gradle app dosyası bulunamadı")

print("Android ayarları ve okul ambleminden cyan bildirim simgesi hazır.")
