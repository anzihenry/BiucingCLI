import java.util.Properties

val projectRoot = if (settings.settingsDir.resolve(".mise.toml").isFile) settings.settingsDir else settings.settingsDir.parentFile
val config = Properties()
val configFile = projectRoot.resolve(".gradle/biucing-environment.properties")
check(configFile.isFile) { "Run make bootstrap (or make ide-setup for an initialized project) before Gradle sync." }
configFile.inputStream().use { config.load(it) }
fun configured(key: String) = java.io.File(checkNotNull(config.getProperty(key)) { "Missing $key; run make ide-setup." }).canonicalFile
check(java.io.File(System.getProperty("java.home")).canonicalFile == configured("java.home")) {
    "Gradle JDK differs from mise. Run make ide-setup and select GRADLE_LOCAL_JAVA_HOME in Android Studio Gradle settings."
}
check(gradle.gradleUserHomeDir.canonicalFile == configured("gradle.user.home")) {
    "Gradle user home differs from project configuration. Set Android Studio Gradle user home to ${configured("gradle.user.home")}, or use make."
}
val local = Properties()
settings.settingsDir.resolve("local.properties").inputStream().use { local.load(it) }
check(java.io.File(local.getProperty("sdk.dir", "")).canonicalFile == configured("sdk.dir")) {
    "SDK differs from project configuration; run make ide-setup."
}
listOf("ANDROID_HOME", "ANDROID_SDK_ROOT").forEach { key ->
    System.getenv(key)?.takeIf { it.isNotEmpty() }?.let {
        check(java.io.File(it).canonicalFile == configured("sdk.dir")) { "$key differs from project SDK." }
    }
}
