// GUI entry point installed beside README.md. Never attach the studio to a console.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Voice Studio")]
[assembly: AssemblyDescription("Voice Studio launcher")]
[assembly: AssemblyProduct("Voice Studio")]

static class Launcher {
    [STAThread]
    public static int Main(string[] args){
        try{
            var home=AppDomain.CurrentDomain.BaseDirectory;
            var py=Path.Combine(home,@".venv\Scripts\pythonw.exe");
            var entry=Path.Combine(home,@"App\tools\studio.pyw");
            if(!File.Exists(py)||!File.Exists(entry))
                throw new FileNotFoundException("Keep Voice Studio.exe in the folder with App and .venv.");
            var mode=args.Length==1 && args[0]=="--manage-downloads"?" --manage-downloads":"";
            var info=new ProcessStartInfo(py,"-s -B -X utf8 \""+entry+"\""+mode){
                WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true
            };
            foreach(string key in new[]{"PYTHONHOME","PYTHONPATH","VIRTUAL_ENV","CU_STUDIO_CHECK"})
                info.EnvironmentVariables.Remove(key);
            foreach(string key in new[]{"PYTHONNOUSERSITE","PYTHONUTF8","HF_HUB_OFFLINE"})
                info.EnvironmentVariables[key]="1";
            using(var child=Process.Start(info)){
                if(child==null)throw new InvalidOperationException("Could not start the local Python environment.");
            }
            return 0;
        }catch(Exception e){
            MessageBox.Show("Voice Studio could not start.\n\n"+e.Message,"Voice Studio",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
