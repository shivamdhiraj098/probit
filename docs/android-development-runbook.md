# Android Development Runbook

This is the proven way to build and test Probit on a USB-connected Android phone.

## Required Android tools

- Android NDK: `28.2.13676358`
- CMake: `3.22.1`
- Connected device with USB debugging enabled and authorised

Flutter deliberately creates an empty CMake task during Android builds to make Android Gradle download and validate the NDK. This task is created by Flutter's own Gradle plugin; it is **not** caused by Firebase, Firestore, Google Sign-In, or application C++ code.

Keep this generated setting in `android/app/build.gradle.kts`:

```kotlin
ndkVersion = flutter.ndkVersion
```

Do not remove Firebase dependencies or native configuration to work around this task. If Android reports that the NDK is missing `source.properties`, reinstall the exact NDK version above with Android SDK Manager.

## Build one debug APK

The project is stored in OneDrive, which can lock generated Android files. Keep temporary Gradle output outside OneDrive for local builds:

```powershell
$env:PROBIT_BUILD_DIR='C:\temp\probit-build'
flutter build apk --debug
```

The APK is produced here:

```text
C:\temp\probit-build\app\outputs\flutter-apk\app-debug.apk
```

If the Flutter command appears to keep running after the APK has been created, do not start another build. Confirm that this file exists and install the completed APK.

## Install and open on the phone

```powershell
C:\Android\sdk\platform-tools\adb.exe install -r C:\temp\probit-build\app\outputs\flutter-apk\app-debug.apk
C:\Android\sdk\platform-tools\adb.exe shell monkey -p com.shivam.probit -c android.intent.category.LAUNCHER 1
```

Confirm it opened:

```powershell
C:\Android\sdk\platform-tools\adb.exe shell dumpsys window
```

The output should show `com.shivam.probit/com.shivam.probit.MainActivity` as the current focus.
