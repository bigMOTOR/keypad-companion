using System.Diagnostics;
using Loupedeck.MotorControlsPlugin;

internal static class CapturePreferencesTests
{
    internal static void Run()
    {
        if(!OperatingSystem.IsMacOS())return;
        var domain="local.keypad-companion.capture-test-"+Guid.NewGuid().ToString("N");
        string Defaults(params string[] args)
        {
            var start=new ProcessStartInfo("/usr/bin/defaults"){UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true};
            foreach(var arg in args)start.ArgumentList.Add(arg);
            using var process=Process.Start(start);
            var output=process.StandardOutput.ReadToEnd();var error=process.StandardError.ReadToEnd();process.WaitForExit();
            if(process.ExitCode!=0)throw new Exception("Fixture preferences command failed: "+error);
            return output.Trim();
        }
        try{
            Defaults("write",domain,"captureSystemAudio","-bool","true");
            Defaults("write",domain,"style","-string","selection");
            foreach(var enabled in new[]{true,false}){
                Defaults("write",domain,"visual-intelligence-active","-bool",enabled?"true":"false");
                if(!MacDashboard.PrepareCapturePanel(domain)||Defaults("read",domain,"visual-intelligence-active")!="0")
                    throw new Exception("Capture retained Siri/Visual Intelligence mode");
                if(Defaults("read",domain,"captureSystemAudio")!="1"||Defaults("read",domain,"style")!="selection")
                    throw new Exception("Capture changed unrelated recording preferences");
            }
            Console.WriteLine("Capture: native preferences disable Siri from on/off states and preserve audio/selection settings.");
        }finally{Defaults("delete",domain);}
    }
}
