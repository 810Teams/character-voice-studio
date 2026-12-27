using System.Reflection;

[assembly: AssemblyVersion(StudioVersion.Number)]
[assembly: AssemblyFileVersion(StudioVersion.Number)]
[assembly: AssemblyInformationalVersion(StudioVersion.Number)]

// Shared by both executables, the Studio UI and the installer.
internal static class StudioVersion {
    internal const string Number = "0.1.0.0";
}
