allprojects {
    repositories {
        google()
        mavenCentral()
    }
}

val configuredBuildDir = System.getenv("PROBIT_BUILD_DIR")
val newBuildDir: Directory =
    if (configuredBuildDir == null) {
        rootProject.layout.buildDirectory.dir("../../build").get()
    } else {
        rootProject.layout.projectDirectory.dir(configuredBuildDir)
    }
rootProject.layout.buildDirectory.value(newBuildDir)

subprojects {
    val newSubprojectBuildDir: Directory = newBuildDir.dir(project.name)
    project.layout.buildDirectory.value(newSubprojectBuildDir)
}
subprojects {
    project.evaluationDependsOn(":app")
}

tasks.register<Delete>("clean") {
    delete(rootProject.layout.buildDirectory)
}
