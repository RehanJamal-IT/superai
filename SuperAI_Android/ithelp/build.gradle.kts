import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

// Settings written by SuperAI (IT desk > 📱 Employee app > Save): where tickets go, company + team name.
val cfg = Properties().apply {
    val f = rootProject.file("ithelp.properties")
    if (f.exists()) f.reader(Charsets.UTF_8).use { load(it) }
}
fun cfgValue(key: String, default: String = "") =
    (cfg.getProperty(key) ?: default).trim().replace("\\", "").replace("\"", "'")

android {
    namespace = "com.metac.ithelp"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.metac.ithelp"
        minSdk = 24              // works on old phones too (Android 7+)
        targetSdk = 36
        versionCode = 4
        versionName = "1.3"
        buildConfigField("String", "IT_EMAIL", "\"${cfgValue("it_email")}\"")
        buildConfigField("String", "COMPANY", "\"${cfgValue("company", "METAC")}\"")
        buildConfigField("String", "TEAM", "\"${cfgValue("team", "IT Support")}\"")
        buildConfigField("String", "IT_PHONE", "\"${cfgValue("it_phone")}\"")
        // who the employee can send to (first = default) + copy for the IT manager's SuperAI ticket system
        buildConfigField("String", "RECIPIENTS", "\"${cfgValue("recipients")}\"")
        buildConfigField("String", "CC_EMAIL", "\"${cfgValue("cc_email")}\"")
        resValue("string", "app_name", "${cfgValue("company", "METAC")} IT Help")
    }

    signingConfigs {
        create("ithelp") {
            storeFile = rootProject.file("superai.keystore")
            storePassword = "superai123"
            keyAlias = "superai"
            keyPassword = "superai123"
        }
    }
    buildTypes {
        debug { signingConfig = signingConfigs.getByName("ithelp") }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("ithelp")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

kotlin {
    compilerOptions { jvmTarget.set(JvmTarget.JVM_17) }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.exifinterface:exifinterface:1.3.7")     // turn camera photos the right way up
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
}
