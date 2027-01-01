[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Anchor,[switch]$CompareOnly)
$ErrorActionPreference = 'Stop'
# A second passive measurement. One sample set per second, twelve sets.
# Do not print identifiers, personal traces, decoded anchor data or process details.
Add-Type -AssemblyName System.Security
Add-Type -TypeDefinition @"
using System;
using System.Text;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
public static class ScopeView {
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct Adapter {
        [MarshalAs(UnmanagedType.ByValTStr,SizeConst=128)] public string Description;
        public uint vendor,product,subsystem,rev;
        public UIntPtr dedicated,system,shared;
        public uint low, high,flags;
    }
    [DllImport("dxgi.dll",ExactSpelling=true)]
    [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
    static extern int CreateDXGIFactory1(ref Guid guid, out IntPtr pp);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    delegate int Next(IntPtr f,uint index,out IntPtr a);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    delegate int Desc(IntPtr a,out Adapter data);
    [UnmanagedFunctionPointer(CallingConvention.StdCall)]
    delegate int Current(IntPtr a);
    static Delegate Via(IntPtr arg,int slot,Type type) {
        return Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(Marshal.ReadIntPtr(arg),slot*IntPtr.Size),type);
    }
    public static bool Valid(byte[] envelope,string card) {
        byte[] mark=Encoding.ASCII.GetBytes("card-check:v1\0");
        if(envelope.Length!=mark.Length+64||card.Length!=32)return false;
        for(int i=0;i<mark.Length;++i)if(envelope[i]!=mark[i])return false;
        byte[] key=new byte[32], v=new byte[mark.Length+16];
        Array.Copy(envelope,mark.Length,key,0,32);
        Array.Copy(mark,v,mark.Length);
        for(int i=0;i<16;++i)v[mark.Length+i]=Convert.ToByte(card.Substring(i*2,2),16);
        int diff=0;
        try {
            using(var mac=new HMACSHA256(key)) {
                byte[] digest=mac.ComputeHash(v);
                for(int i=0;i<32;++i)diff|=digest[i]^envelope[mark.Length+32+i];
                Array.Clear(digest,0,digest.Length);
            }
            return diff==0;
        } finally { Array.Clear(key,0,key.Length);Array.Clear(v,0,v.Length); }
    }
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct DeviceName {
        public IntPtr name;
        public uint handle, low,high;
    }
    [DllImport("cfgmgr32.dll",ExactSpelling=true,CharSet=CharSet.Unicode)]
    [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
    static extern uint CM_Get_Device_Interface_List_SizeW(out uint n,ref Guid g,string device,uint flags);
    [DllImport("cfgmgr32.dll",ExactSpelling=true,CharSet=CharSet.Unicode)]
    [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
    static extern uint CM_Get_Device_Interface_ListW(ref Guid g,string device,[Out] char[] data,uint n,uint flags);
    [DllImport("gdi32.dll",ExactSpelling=true)]
    [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
    static extern int D3DKMTOpenAdapterFromDeviceName(ref DeviceName device);
    [DllImport("gdi32.dll",ExactSpelling=true)]
    [DefaultDllImportSearchPaths(DllImportSearchPath.System32)]
    static extern int D3DKMTCloseAdapter(ref uint handle);
    public static string Physical(string device) {
        Guid g=new Guid(0x1ca05180,0xa699,0x450a,0x9a,0x0c,0xde,0x4f,0xbe,0x3d,0xdd,0x89);
        uint n;
        if(CM_Get_Device_Interface_List_SizeW(out n,ref g,device,0)!=0||n<3||n>65536)
            throw new InvalidOperationException("No interface size");
        char[] buffer=new char[n];
        if(CM_Get_Device_Interface_ListW(ref g,device,buffer,n,0)!=0||buffer[n-1]!=0||buffer[n-2]!=0)
            throw new InvalidOperationException("No interface list");
        string[] names=new string(buffer).Split(new char[]{'\0'},StringSplitOptions.RemoveEmptyEntries);
        if(names.Length!=1)throw new InvalidOperationException("Ambiguous interface");
        DeviceName info=new DeviceName();
        info.name=Marshal.StringToHGlobalUni(names[0]);
        try {
            if(D3DKMTOpenAdapterFromDeviceName(ref info)!=0)throw new InvalidOperationException("No display adapter");
            try {
                if(info.handle==0||(info.low|info.high)==0)throw new InvalidOperationException("No adapter identity");
                return info.high.ToString("x8")+"_"+info.low.ToString("x8");
            } finally {
                if(D3DKMTCloseAdapter(ref info.handle)!=0)throw new InvalidOperationException("Adapter cleanup failed");
            }
        } finally { Marshal.FreeHGlobal(info.name); }
    }
    public static int SameModel { get; private set; }
    public static string Find(uint id,uint subsystem,string selected) {
        if(IntPtr.Size!=8||Marshal.SizeOf(typeof(Adapter))!=312)throw new InvalidOperationException("DXGI ABI");
        var type=new Guid(0x770aae78,0xf26f,0x4dba,0xa8,0x29,0x25,0x3c,0x83,0xd1,0xb3,0x87);
        IntPtr f;
        Marshal.ThrowExceptionForHR(CreateDXGIFactory1(ref type,out f));
        string answer=null;bool end=false;SameModel=0;
        var known=new HashSet<string>();
        try {
            Next next=(Next)Via(f,12,typeof(Next));
            for(uint n=0;n<64;n++) {
                IntPtr a;
                int hr=next(f,n,out a);
                if(hr==unchecked((int)0x887a0002)){end=true;break;}
                Marshal.ThrowExceptionForHR(hr);
                try {
                    Adapter d;
                    Marshal.ThrowExceptionForHR(((Desc)Via(a,10,typeof(Desc)))(a,out d));
                    string lu=d.high.ToString("x8")+"_"+d.low.ToString("x8");
                    if(!known.Add(lu))throw new InvalidOperationException("duplicate adapter");
                    if(d.flags==0&&d.vendor==0x10de&&d.product==(id>>16)&&(id&65535)==d.vendor&&d.subsystem==subsystem) {
                        SameModel++;
                        if(lu!=selected)continue;
                        if(answer!=null||((d.low|d.high)==0))throw new InvalidOperationException("ambiguous adapter");
                        answer=lu;
                    }
                } finally { Marshal.Release(a); }
            }
            if(!end||answer==null||((Current)Via(f,13,typeof(Current)))(f)==0)throw new InvalidOperationException("adapter unavailable");
            return answer;
        } finally { Marshal.Release(f); }
    }
    public static int[] Count(System.Collections.IEnumerable items,string target,int[] clients) {
        int[] seen=new int[7];
        var rows=new HashSet<string>();
        foreach (object obj in items) {
            var r=(string[])obj;
            string key=r[0].ToLowerInvariant();
            if(!rows.Add(key))throw new InvalidOperationException("duplicate");
            string[] fs=key.Split(new string[]{"_luid_0x","_0x","_phys_","_eng_","_engtype_"},StringSplitOptions.None);
            if(fs.Length!=6||!fs[0].StartsWith("pid_")||fs[1].Length!=8||fs[2].Length!=8||fs[5].Length==0)throw new InvalidOperationException("format");
            int pid=int.Parse(fs[0].Substring(4));
            if(pid<1||int.Parse(fs[3])<0||int.Parse(fs[4])<0)throw new InvalidOperationException("instance");
            if(Convert.ToUInt32(fs[1],16)==0&&Convert.ToUInt32(fs[2],16)==0)throw new InvalidOperationException("invalid LUID");
            bool mine=fs[1]+"_"+fs[2]==target, label=fs[5].Contains("compute")||fs[5].Contains("cuda");
            if(mine&&fs[3]!="0")throw new InvalidOperationException("node");
            double x=double.Parse(r[1],System.Globalization.CultureInfo.InvariantCulture);
            if(uint.Parse(r[2])>1||double.IsNaN(x)||double.IsInfinity(x)||x<0)throw new InvalidOperationException("status");
            if(mine) {
                seen[0]=1;
                if(label)seen[2]=1;
                if(x>=35) {
                    seen[4]=1;
                    if(!label)seen[5]=1;
                    if(fs[5]=="3d"&&Array.IndexOf(clients,pid)>=0)seen[6]=1;
                }
            } else {
                seen[1]=1;
                if(label)seen[3]=1;
            }
        }
        if(seen[0]==0)throw new InvalidOperationException("no target");
        seen[2]=1-seen[2];
        return seen;
    }
}
"@
function Get-StudyAdapter {
    $gpu = @(& "$env:WINDIR\System32\nvidia-smi.exe" --query-gpu=uuid,pci.device_id,pci.sub_device_id,pci.bus_id --format=csv,noheader,nounits)
    if ($LASTEXITCODE -ne 0 -or $gpu.Count -ne 1 -or $gpu[0] -notmatch '^GPU-([0-9a-f-]{36}), 0x([0-9a-f]{8}), 0x([0-9a-f]{8}), 00000000:([0-9a-f]{2}):([0-9a-f]{2})[.]([0-7])$') { throw 'Single device required' }
    $clear = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($Anchor),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
    try {
        if (-not [ScopeView]::Valid($clear,$Matches[1].Replace('-',''))) {throw 'Device mismatch'}
        $bus=[Convert]::ToUInt32($Matches[4],16)
        $addr=65536*[Convert]::ToUInt32($Matches[5],16)+[Convert]::ToUInt32($Matches[6],16)
        $model=[Convert]::ToUInt32($Matches[2],16)
        $subsystem=[Convert]::ToUInt32($Matches[3],16)
        $devices=@(Get-PnpDevice -Class Display -PresentOnly | Where-Object { $_.Status -eq 'OK' -and $_.InstanceId.StartsWith('PCI\VEN_10DE') })
        $chosen=@(foreach($d in $devices) {
            $pos=Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_BusNumber','DEVPKEY_Device_Address'
            $matching=@($pos|Where-Object {($_.KeyName -eq 'DEVPKEY_Device_BusNumber' -and $_.Data -eq $bus) -or ($_.KeyName -eq 'DEVPKEY_Device_Address' -and $_.Data -eq $addr)})
            if ($matching.Count -eq 2){$d.InstanceId}
        })
        if($chosen.Count -ne 1){throw 'PnP address mismatch'}
        return [ScopeView]::Find($model,$subsystem,[ScopeView]::Physical($chosen[0]))
    } finally { [Array]::Clear($clear,0,$clear.Length) }
}
$selected=Get-StudyAdapter
$ambiguous=[ScopeView]::SameModel -gt 1
if ($CompareOnly) {
    $checked=$selected | & python -I -B -S "$PSScriptRoot\adapter_link.py" $Anchor
    if ($LASTEXITCODE -ne 0 -or $checked -cnotin @('MATCH-NONUNIQUE','MATCH-UNIQUE')) {throw 'Cross-check failed'}
    if ($ambiguous -and $checked -cne 'MATCH-NONUNIQUE') {throw 'Inventory disagreement'}
    if ((Get-StudyAdapter) -cne $selected) {throw 'Changed adapter'}
    [ordered]@{linked=$true;model_ambiguous=$ambiguous;vendor_product_ambiguous=($checked -ceq 'MATCH-NONUNIQUE')} | ConvertTo-Json -Compress
    return
}
$clients=@((Get-Process -Name 'kryptex_peakminer').Id)
$counts=[ordered]@{target=0;foreign=0;neither_label=0;foreign_label=0;busy=0;busy_without_label=0;mining_3d=0}
$headers=@($counts.Keys)
$n=0
Get-Counter -Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval 1 -MaxSamples 12 | ForEach-Object {
    $records=New-Object 'System.Collections.Generic.List[string[]]'
    foreach($row in $_.CounterSamples){
        $records.Add([string[]]@($row.InstanceName,$row.CookedValue.ToString('R',[Globalization.CultureInfo]::InvariantCulture),$row.Status.ToString()))
    }
    $alive=@((Get-Process -Name 'kryptex_peakminer').Id | Where-Object {$_ -in $clients})
    $flags=[ScopeView]::Count($records,$selected,[int[]]$alive)
    for($k=0;$k -lt 7;$k++){ $counts[$headers[$k]]+=$flags[$k] }
    $clients=$alive
    $n++
}
if($n -ne 12 -or (Get-StudyAdapter) -cne $selected -or ([ScopeView]::SameModel -gt 1) -ne $ambiguous){throw 'Incomplete observation'}
[ordered]@{samples=$n;counts=$counts;model_ambiguous=$ambiguous}|ConvertTo-Json -Compress
