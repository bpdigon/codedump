# A03 — NuGet supply-chain hardening (.NET)

## 1. Lock the dependency graph

Enable repeatable restore so CI builds exactly the graph you reviewed:

```xml
<!-- Directory.Build.props -->
<Project>
  <PropertyGroup>
    <RestorePackagesWithLockFile>true</RestorePackagesWithLockFile>
    <!-- CI sets this so restore FAILS if the lockfile is out of date,
         instead of silently regenerating it. -->
    <RestoreLockedMode Condition="'$(CI)' == 'true'">true</RestoreLockedMode>
  </PropertyGroup>
</Project>
```

Commit the generated `packages.lock.json` files.

## 2. Central Package Management

One reviewed version per package across the whole solution — no per-project
drift, one place for security bumps:

```xml
<!-- Directory.Packages.props -->
<Project>
  <PropertyGroup>
    <ManagePackageVersionsCentrally>true</ManagePackageVersionsCentrally>
  </PropertyGroup>
  <ItemGroup>
    <PackageVersion Include="Microsoft.EntityFrameworkCore.SqlServer" Version="8.0.8" />
    <PackageVersion Include="Dapper" Version="2.1.35" />
  </ItemGroup>
</Project>
```

## 3. Vulnerability audit at restore time

NuGetAudit (SDK 8+) surfaces known CVEs during `dotnet restore`. Make
vulnerable transitive packages break the build, not just warn:

```xml
<PropertyGroup>
  <NuGetAudit>true</NuGetAudit>
  <NuGetAuditMode>all</NuGetAuditMode>            <!-- direct + transitive -->
  <NuGetAuditLevel>low</NuGetAuditLevel>
  <WarningsAsErrors>$(WarningsAsErrors);NU1901;NU1902;NU1903;NU1904</WarningsAsErrors>
</PropertyGroup>
```

On-demand check: `dotnet list package --vulnerable --include-transitive`.

## 4. Package source mapping (anti dependency-confusion)

If you host internal packages, map their prefix to your private feed so a
same-named public package can never be substituted:

```xml
<!-- nuget.config -->
<configuration>
  <packageSources>
    <clear />
    <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
    <add key="internal" value="https://pkgs.example.com/nuget/v3/index.json" />
  </packageSources>
  <packageSourceMapping>
    <packageSource key="nuget.org">
      <package pattern="*" />
    </packageSource>
    <packageSource key="internal">
      <package pattern="MyCompany.*" />
    </packageSource>
  </packageSourceMapping>
</configuration>
```

## 5. Verify signatures

`dotnet nuget verify <package.nupkg>` checks author/repository signatures;
`signatureValidationMode: require` in `nuget.config` enforces it at restore
on supported platforms.
