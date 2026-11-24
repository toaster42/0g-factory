@{
    RootModule        = 'src/MdLinkDoctor.psm1'
    ModuleVersion     = '1.0.0'
    GUID              = 'e4f8b2c1-7d3a-4b9f-9a12-5c6d8e0f1a2b'
    Author            = 'Software Factory'
    CompanyName       = 'Software Factory'
    Copyright         = '(c) Software Factory. All rights reserved.'
    Description       = 'Zero-dependency PowerShell Markdown local link, GFM heading anchor, and orphan file validator.'
    PowerShellVersion = '5.1'
    FunctionsToExport = @(
        'New-MdScanOptions',
        'New-MdLinkReference',
        'New-MdDocument',
        'New-MdBrokenLink',
        'New-MdDoctorReport',
        'Get-CanonicalPath',
        'ConvertTo-NormalizedRelPath',
        'Test-PathWithinRoot',
        'Get-MdScanFiles',
        'ConvertTo-GfmSlug',
        'ConvertFrom-MdContent',
        'ConvertFrom-MdDocument',
        'Invoke-MdValidation',
        'Get-MdLinkDoctorUsage',
        'Resolve-MdLinkDoctorCliArgs',
        'Format-MdLinkDoctorTable',
        'Format-MdLinkDoctorJson',
        'Invoke-MdLinkDoctor'
    )
    CmdletsToExport   = @()
    VariablesToExport = @()
    AliasesToExport   = @()
}
