# Asset Management Application


## Installation
Clone this repository and import into **Android Studio**
```bash
git clone git@gitlab.com:prologicsolutions/access-management-app.git
```


## Architecture
This application follows the MVVM(Model-View-ViewModel) approach along with the Repository & Single Activity Architecture
The View communicates with the ViewModel 
The ViewModel communicates with the repository to perform the necessary action 
The Repository may consist of RemoteSource for the api communication and LocalSource for local database communication

##Used Resources
[Jetpack(navigation,room,viewModel,hilt,datastore)](https://developer.android.com/jetpack?gclsrc=ds&gclsrc=ds&gclid=CLvoj8u2nPQCFUfN1AodDuYE5w)
[Firebase(crashlytics,analytics,messaging)](https://firebase.google.com/?gclsrc=ds&gclsrc=ds&gclid=CM3h0-C2nPQCFQiJjgodN_UFjQ)
[Retrofit](https://square.github.io/retrofit/)
[Timber](https://github.com/JakeWharton/timber)
[LoggingInterceptor](https://github.com/square/okhttp/tree/master/okhttp-logging-interceptor)
[Glide](https://github.com/bumptech/glide)

## Building and testing without Android Studio
The build needs JDK 21 and the Android SDK with platform 35, as in the `cimg/android:2026.12.1` image. The versions of the build plugins and libraries are in `gradle/libs.versions.toml`. From the repository root, this builds the debug APK and runs the unit tests; the Gradle cache lives in the Docker volume `am-gradle-cache-2026`, and the source is copied into the container so no build output lands in the repo:
```bash
# once: the image's build user (uid 1001) must own the cache volume
docker run --rm --platform linux/amd64 --user root -v am-gradle-cache-2026:/home/circleci/.gradle \
  cimg/android:2026.12.1 chown 1001:1002 /home/circleci/.gradle

docker run --rm --platform linux/amd64 \
  -v "$PWD/mobile/access-management-app":/src:ro -v am-gradle-cache-2026:/home/circleci/.gradle \
  cimg/android:2026.12.1 bash -c 'mkdir -p ~/w && tar -C /src --exclude=./build --exclude=./app/build --exclude=./.gradle --exclude=./.kotlin -cf - . | tar -C ~/w -xf - && cd ~/w && ./gradlew --no-daemon assembleDebug testDebugUnitTest'
```
With a warm Gradle cache a run takes about five minutes on an Apple Silicon Mac (the image is amd64 only). Add `lintDebug` to run lint; it only reports warnings that aren't in `app/lint-baseline.xml`, apart from outdated dependency versions, which it always reports. The older volume `am-gradle-cache` belongs to `cimg/android:2021.10` (uid 3434), which builds the app up to Android upgrade step 1.

Debug builds talk to a local test server, `http://10.0.2.2:8001/api/v1/` (the host's port 8001, seen from the emulator); `-PamsApiBaseUrl=<url>` points them elsewhere. Release builds always use production. How to start the test server and what to check by hand: *Manual checklist* in `docs/plan-android-upgrade.md`.

## The server API
The app talks to the Django API in `backend/asset-management-tool`. The server's API contract test (`asset_management_system/test_api_contract.py`, `client_flows()`) sends the same requests as the app, and `test_android_writes.py` tests the maintenance log and water test saves. Change those together with the Retrofit services. How the app and the API fit, and the mismatches that are left, are in `docs/architecture.md` under *Android app and the API*.

## Generating signed APK
From Android Studio:
1. ***Build*** menu
2. ***Generate Signed APK...***
3. Fill in the keystore information *(you only need to do this once manually and then let Android Studio remember it)*


## Contributing

1. Fork it
2. Create your feature branch (git checkout -b my-new-feature)
3. Commit your changes (git commit -m 'Add some feature')
4. Run the linter (ruby lint.rb').
5. Push your branch (git push origin my-new-feature)
6. Create a new Pull Request