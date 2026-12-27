// File Explorer opens on behalf of the foreground desktop window, not the Python pipe worker.
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;

internal static class FolderWindow {
    const int SW_SHOWNORMAL=1, SW_RESTORE=9;
    const uint SWP_NOSIZE=1, SWP_NOMOVE=2, SWP_NOACTIVATE=16, SWP_NOOWNERZORDER=512, SWP_ASYNCWINDOWPOS=16384;
    const uint GA_ROOT=2;
    [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
    static extern IntPtr ShellExecute(IntPtr owner,string verb,string file,string args,string cwd,int show);
    [DllImport("user32.dll")] static extern IntPtr GetShellWindow();
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr hwnd,uint flag);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(uint pid);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr hwnd,int command);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hwnd,IntPtr after,int x,int y,int w,int h,uint flags);
    static int request;

    public static void Open(IntPtr owner,string directory){
        if(String.IsNullOrEmpty(directory)||!Path.IsPathRooted(directory)||!Directory.Exists(directory))
            throw new DirectoryNotFoundException();
        string path=Path.GetFullPath(directory);
        int token=++request;
        uint pid;
        if(GetForegroundWindow()==owner && GetWindowThreadProcessId(GetShellWindow(),out pid)!=0 && pid!=0)
            AllowSetForegroundWindow(pid);
        // Let Windows select the correct Explorer window or tab and respect folder preferences.
        if(ShellExecute(owner,"open",path,null,null,SW_SHOWNORMAL).ToInt64()<=32)
            throw new IOException("File Explorer could not open this folder.");
        EnsureVisible(owner,path,token);
    }

    static void Release(object value){
        if(value!=null&&Marshal.IsComObject(value))Marshal.ReleaseComObject(value);
    }

    // Match the complete local path. Several characters can have a folder called Voice.
    internal static IntPtr Find(string path){
        object shell=null,windows=null;
        try{
            shell=Activator.CreateInstance(Type.GetTypeFromProgID("Shell.Application"));
            windows=((dynamic)shell).Windows();
            int count=((dynamic)windows).Count;
            for(int i=0;i<count;i++){
                object item=null;
                try{
                    item=((dynamic)windows).Item(i);
                    if(item==null)continue;
                    Uri uri;
                    string url=((dynamic)item).LocationURL;
                    if(!Uri.TryCreate(url,UriKind.Absolute,out uri)||!uri.IsFile)continue;
                    if(!String.Equals(uri.LocalPath.TrimEnd('\\'),path.TrimEnd('\\'),StringComparison.OrdinalIgnoreCase))continue;
                    IntPtr hwnd=new IntPtr((long)((dynamic)item).HWND);
                    IntPtr root=GetAncestor(hwnd,GA_ROOT);
                    if(root!=IntPtr.Zero&&IsWindowVisible(root))return root;
                }catch(COMException){} // A tab may have closed during enumeration.
                finally{Release(item);}
            }
        }finally{Release(windows);Release(shell);}
        return IntPtr.Zero;
    }

    // Normally ShellExecute is enough. A reused or minimized window can stay behind Studio.
    // Retry briefly while Studio still owns focus. Never pin Explorer or interrupt a later app switch.
    static async void EnsureVisible(IntPtr owner,string path,int token){
        try{
            foreach(int delay in new[]{90,140,250,450,750,1100}){
                await Task.Delay(delay);
                if(token!=request||GetForegroundWindow()!=owner)return;
                var target=await Task.Run(()=>Find(path));
                if(token!=request||GetForegroundWindow()!=owner)return;
                if(target==IntPtr.Zero)continue;
                if(IsIconic(target))ShowWindowAsync(target,SW_RESTORE);
                if(SetForegroundWindow(target))return;
                if(GetForegroundWindow()==owner)
                    SetWindowPos(target,IntPtr.Zero,0,0,0,0,SWP_NOACTIVATE|SWP_NOMOVE|SWP_NOSIZE|SWP_NOOWNERZORDER|SWP_ASYNCWINDOWPOS);
            }
        }catch(Exception ex){
            // Shell launch already succeeded, so a failed optional focus check must not close Studio.
            Console.Error.WriteLine("Explorer activation: "+ex.Message);
        }
    }
}
