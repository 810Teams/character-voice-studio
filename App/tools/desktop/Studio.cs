// Windows view. The only IPC channel is a pair of anonymous pipes to the launching Python process.
using System;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class StudioWindow : Form {
    readonly string Page;
    readonly bool resources;
    readonly WebView2 view=new WebView2();
    readonly string tools=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,".."));
    readonly string cache, snapshot;
    readonly bool check, render;
    bool ready, exiting;
    readonly HashSet<int> folderRequests=new HashSet<int>();
    readonly StreamWriter writer=new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false)){AutoFlush=true};
    readonly JavaScriptSerializer codec=new JavaScriptSerializer {MaxJsonLength=32000000};
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h,int id,ref int val,int len);
    [STAThread] public static void Main(string[] args){
        try{
            SetProcessDpiAwarenessContext(new IntPtr(-4));
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new StudioWindow(args));
        }catch(Exception ex){Console.Error.WriteLine(ex); Environment.ExitCode=2;}
    }
    protected override bool ShowWithoutActivation { get {return check;} }
    StudioWindow(string[] args){
        cache=args[0];
        resources=args.Length>1 && args[1]=="--resources";
        int offset=resources?2:1;
        check=args.Length>offset;render=args.Length>offset+1;snapshot=check?args[offset]:null;
        Page="https://studio.invalid/"+(resources?"resources.html":"index.html");
        Text="Voice Studio  \u00b7  v"+StudioVersion.Number;
        BackColor=Color.FromArgb(19,20,28);
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode=AutoScaleMode.None;
        StartPosition=FormStartPosition.CenterScreen;
        double scale;
        using(Graphics g=Graphics.FromHwnd(IntPtr.Zero))scale=g.DpiX/96.0;
        var bounds=Screen.PrimaryScreen.WorkingArea;
        MinimumSize=new Size(Math.Min(bounds.Width,(int)((resources?600:870)*scale)),Math.Min(bounds.Height,(int)((resources?500:610)*scale)));
        ClientSize=new Size(Math.Min(bounds.Width-36,(int)((resources?930:1490)*scale)),Math.Min(bounds.Height-(int)(85*scale),(int)((resources?755:942)*scale)));
        if(check){Opacity=0;ShowInTaskbar=false;}
        view.DefaultBackgroundColor=BackColor;
        view.Dock=DockStyle.Fill;Controls.Add(view);
        Shown+=Start;
        FormClosing+=(s,e)=>{
            if(!check && !exiting && ready && e.CloseReason==CloseReason.UserClosing){
                e.Cancel=true;view.CoreWebView2.ExecuteScriptAsync("window.requestClose()");
            }
        };
    }
    void Fail(Exception ex){Console.Error.WriteLine(ex); Environment.ExitCode=3;exiting=true;Close();}
    async void Start(object sender,EventArgs ev){
        try{
            int dark=1;DwmSetWindowAttribute(Handle,20,ref dark,4);
            var opts=new CoreWebView2EnvironmentOptions("--disable-gpu --disable-background-networking --disable-component-update --no-first-run --disable-extensions");
            var env=await CoreWebView2Environment.CreateAsync(null,cache,opts);
            await view.EnsureCoreWebView2Async(env);
            var web=view.CoreWebView2;
            web.Settings.AreDevToolsEnabled=false;
            web.Settings.AreDefaultContextMenusEnabled=false;
            web.Settings.IsStatusBarEnabled=false;
            web.Settings.IsZoomControlEnabled=false;
            web.Settings.IsSwipeNavigationEnabled=false;
            web.Settings.AreBrowserAcceleratorKeysEnabled=false;
            web.Settings.IsPasswordAutosaveEnabled=false;
            web.Settings.IsGeneralAutofillEnabled=false;
            web.Settings.AreHostObjectsAllowed=false;
            web.Settings.IsBuiltInErrorPageEnabled=false;
            await web.AddScriptToExecuteOnDocumentCreatedAsync("window.studioVersion="+codec.Serialize(StudioVersion.Number)+";");
            web.SetVirtualHostNameToFolderMapping("studio.invalid",Path.Combine(tools,"ui"),CoreWebView2HostResourceAccessKind.Deny);
            web.NavigationStarting+=(s,e)=>{if(e.Uri!=Page||ready)e.Cancel=true;};
            web.NewWindowRequested+=(s,e)=>e.Handled=true;
            web.DownloadStarting+=(s,e)=>e.Cancel=true;
            web.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
            web.ProcessFailed+=(s,e)=>{if(e.ProcessFailedKind==CoreWebView2ProcessFailedKind.RenderProcessExited)Fail(new Exception("Window process exited"));};
            web.WebMessageReceived+=Message;
            web.NavigationCompleted+=async (s,e)=>{
                if(!e.IsSuccess){if(!ready)Fail(new Exception(e.WebErrorStatus.ToString()));return;}
                ready=true;
                if(check)await web.ExecuteScriptAsync("window.runTests("+(render?"true":"false")+")");
            };
            Receive();
            web.Navigate(Page);
        }catch(Exception ex){Fail(ex);}
    }
    async void Receive(){
        try{
            using(var reader=new StreamReader(Console.OpenStandardInput(),Encoding.UTF8)){
                while(!exiting){
                    string msg=await reader.ReadLineAsync();
                    if(msg==null){exiting=true;Close();return;}
                    // Only the Python bridge can resolve a folder. Never use a path supplied by JS.
                    if(folderRequests.Count>0&&!exiting){
                        var reply=codec.Deserialize<Dictionary<string,object>>(msg);
                        if(reply.ContainsKey("id")&&folderRequests.Remove(Convert.ToInt32(reply["id"]))&&reply.ContainsKey("result")){
                            try{
                                if(check)throw new InvalidOperationException();
                                FolderWindow.Open(Handle,reply["result"] as string);
                                reply["result"]=true;
                            }catch(Exception){
                                reply.Remove("result");
                                reply["error"]="Could not open the folder. Check that it is available and try again.";
                            }
                            msg=codec.Serialize(reply);
                        }
                    }
                    if(!exiting)view.CoreWebView2.PostWebMessageAsJson(msg);
                }
            }
        }catch(Exception ex){if(!exiting)Fail(ex);}
    }
    // Keep the import and MP3 destinations independent for each installation.
    public static string PickerStart(string app,string setting){
        try{
            var p=File.ReadAllText(Path.Combine(app,".cache",setting),Encoding.UTF8);
            if(Path.IsPathRooted(p)&&Directory.Exists(p))return p;
        }catch(IOException){}catch(UnauthorizedAccessException){}catch(ArgumentException){}
        return Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
    }
    public static void RememberAudio(string app,string file){
        if(!File.Exists(file))return;
        try{
            var cache=Path.Combine(app,".cache");
            Directory.CreateDirectory(cache);
            File.WriteAllText(Path.Combine(cache,"audio-folder.txt"),Path.GetDirectoryName(Path.GetFullPath(file)),new UTF8Encoding(false));
        }catch(IOException){}catch(UnauthorizedAccessException){}
    }
    async void Message(object sender,CoreWebView2WebMessageReceivedEventArgs ev){
        if(ev.Source!=Page||exiting)return;
        try{
            var request=codec.Deserialize<Dictionary<string,object>>(ev.WebMessageAsJson);
            var op=(string)request["op"];
            var id=Convert.ToInt32(request["id"]);
            string chosen="";
            var audioFiles=new List<string>();
            if(op=="exit"){exiting=true;Close();return;}
            if(check && (op=="snapshot"||op=="resize")){
                string option=(string)request["option"];
                if(op=="resize"){
                    double s;
                    using(Graphics g=CreateGraphics())s=g.DpiX/96.0;
                    int w=option=="small"?970:option=="wide"?1920:1490;
                    int h=option=="small"?640:option=="wide"?1100:942;
                    ClientSize=new Size((int)(w*s),(int)(h*s));
                    await Task.Delay(200);
                }else{
                    if(!System.Text.RegularExpressions.Regex.IsMatch(option,@"^[A-Za-z0-9-]{1,24}$"))return;
                    using(var f=File.Create(Path.Combine(snapshot,option+".png"))){
                        await view.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);
                    }
                }
                view.CoreWebView2.PostWebMessageAsJson(codec.Serialize(new {id=id,result=true}));
                return;
            }
            if(resources){writer.WriteLine(codec.Serialize(request));return;}
            bool archive=op=="exportWork"||op=="inspectWork";
            bool mp3=op=="export"||op=="exportBatch";
            if(((archive||mp3||op=="pickExportFolder")&&!check)||op=="import"||op=="openFile"||op=="saveFile"||op=="pickRoot"){
                if(check)throw new Exception("File dialog disabled in tests");
                // WebView2 does not support modal dialogs inside a synchronous event handler.
                if(op=="import" && ev.AdditionalObjects!=null && ev.AdditionalObjects.Count>0){
                    foreach(var item in ev.AdditionalObjects){
                        var file=item as CoreWebView2File;
                        if(file!=null)audioFiles.Add(file.Path);
                    }
                    if(audioFiles.Count>0)chosen=audioFiles[0];
                }
                await Task.Yield();
                var app=Directory.GetParent(tools).FullName;
                if(op=="exportBatch"){
                    using(var dialog=new FolderBrowserDialog()){
                        dialog.Description="Choose a folder for the MP3 files. Existing files will be kept.";
                        dialog.ShowNewFolderButton=true;
                        dialog.SelectedPath=PickerStart(app,"mp3-folder.txt");
                        if(dialog.ShowDialog(this)==DialogResult.OK)chosen=dialog.SelectedPath;
                    }
                }else if(op=="pickRoot"||op=="pickExportFolder"){
                    using(var dialog=new FolderBrowserDialog()){
                        var data=(Dictionary<string,object>)request["data"];
                        bool exporting=op=="pickExportFolder";
                        dialog.Description=exporting?"Choose a folder for this export. You can review the destination before copying.":
                            data.ContainsKey("excluded")&&Convert.ToBoolean(data["excluded"])?
                            "Choose an individual character folder to exclude.":"Choose a folder containing character folders.";
                        dialog.ShowNewFolderButton=exporting;
                        var current=(string)request["option"];
                        if(Directory.Exists(current))dialog.SelectedPath=current;
                        if(dialog.ShowDialog(this)==DialogResult.OK)chosen=dialog.SelectedPath;
                    }
                }else if(chosen==""){
                    bool saving=op=="saveFile"||op=="export"||op=="exportWork";
                    using(FileDialog dialog=saving?(FileDialog)new SaveFileDialog():new OpenFileDialog()){
                        dialog.RestoreDirectory=true;dialog.AddExtension=true;
                        dialog.InitialDirectory=Path.Combine(app,"Works",op=="saveFile"?"Drafts":op=="openFile"?"":"Recordings");
                        if(archive){
                            dialog.InitialDirectory=Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
                            dialog.Title=saving?"Export your Voice Studio work":"Preview a Voice Studio archive";
                            dialog.Filter="Voice Studio work (*.zip)|*.zip";
                            dialog.DefaultExt="zip";
                            if(saving)((SaveFileDialog)dialog).OverwritePrompt=false;
                        }else if(op=="import"){
                            dialog.Title="Select one or more voice samples";
                            ((OpenFileDialog)dialog).Multiselect=true;
                            dialog.InitialDirectory=PickerStart(app,"audio-folder.txt");
                            dialog.Filter="Audio or video|*.wav;*.mp3;*.ogg;*.oga;*.flac;*.opus;*.m4a;*.aac;*.webm;*.mp4;*.mkv;*.mov;*.wma;*.aif;*.aiff;*.m4v|All files|*.*";
                        }else if(op=="export"){
                            dialog.Title="Save MP3";
                            dialog.InitialDirectory=PickerStart(app,"mp3-folder.txt");
                            dialog.Filter="MP3 recording|*.mp3";
                            dialog.DefaultExt="mp3";
                            ((SaveFileDialog)dialog).OverwritePrompt=false;
                            dialog.FileOk+=(s,e)=>{
                                if(!File.Exists(dialog.FileName))return;
                                e.Cancel=true;
                                MessageBox.Show(this,"A file with that name already exists. Choose a new name to keep both files.",
                                                "Save MP3",MessageBoxButtons.OK,MessageBoxIcon.Information);
                            };
                        }
                        else dialog.Filter="Voice Studio|*.cuvoice";
                        if(saving)dialog.FileName=Path.GetFileName((string)request["option"]);
                        if(dialog.ShowDialog(this)==DialogResult.OK){
                            chosen=dialog.FileName;
                            if(op=="import"){
                                audioFiles.AddRange(dialog.FileNames);
                                RememberAudio(app,chosen);
                            }
                        }
                    }
                }
                if(chosen==""){view.CoreWebView2.PostWebMessageAsJson(codec.Serialize(new {id=id,result=(object)null}));return;}
            }
            request["selectedPath"]=op=="import" && audioFiles.Count>1?(object)audioFiles:chosen;
            if(op=="folder")folderRequests.Add(id);
            writer.WriteLine(codec.Serialize(request));
        }catch(Exception ex){Fail(ex);}
    }
}
