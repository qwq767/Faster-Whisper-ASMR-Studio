// Local WPF front end. Original 146 inference, verification, download and resume protocol.
using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Diagnostics;
using System.Globalization;
using System.Reflection;
using System.Threading;
using System.Text.RegularExpressions;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Markup;
using System.Windows.Threading;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Web.Script.Serialization;
using Forms=System.Windows.Forms;
using Map=System.Collections.Generic.Dictionary<string,object>;

[assembly: AssemblyTitle("Faster-Whisper-ASMR-Studio")]
[assembly: AssemblyProduct("Faster-Whisper-ASMR-Studio")]
[assembly: AssemblyDescription("Faster-Whisper-ASMR-Studio")]
[assembly: AssemblyVersion("0.1.0.2")]
[assembly: AssemblyFileVersion("0.1.0.2")]
[assembly: AssemblyInformationalVersion("0.1.0-rc.2")]

public sealed class Track : INotifyPropertyChanged {
    public event PropertyChangedEventHandler PropertyChanged;
    public string Full {get;set;}
    public string Name {get;set;}
    public long Bytes {get;set;}
    public string Detail {get;set;}
    public string Number {get;set;}
    public string Status {get;set;}
    public string Ink {get;set;}
    public bool Editable {get;set;}
    public void Refresh() {
        if (PropertyChanged!=null) PropertyChanged(this,new PropertyChangedEventArgs(""));
    }
}

internal static class Start {
    static string Quote(string value) {
        var s=new StringBuilder("\"");int n=0;
        foreach(char c in value) {
            if(c=='\\'){n++;continue;}
            s.Append('\\',c=='"'?2*n+1:n); n=0; s.Append(c);
        }
        return s.Append('\\',2*n).Append('"').ToString();
    }
    static readonly string Root=FindRoot();
    static string FindRoot(){
        string b=AppDomain.CurrentDomain.BaseDirectory;
        if(!File.Exists(Path.Combine(b,@"app\launch147.py"))) b=Path.GetFullPath(Path.Combine(b,".."));
        return Path.GetFullPath(b).TrimEnd('\\');
    }
    static string At(string s){return Path.Combine(Root,s);}
    static string Work(string file){return At(Path.Combine(@"work\146",file));}
    static string Get(Map m,string k,string d=""){object v;return m!=null && m.TryGetValue(k,out v) && v!=null ? Convert.ToString(v,CultureInfo.InvariantCulture) : d;}
    static int Num(Map m,string k,int d=0){int n;return Int32.TryParse(Get(m,k),out n)?n:d;}
    static Map Decode(string v){try{return new JavaScriptSerializer{MaxJsonLength=33554432}.Deserialize<Map>(v);}catch{return null;}}
    static string Contents(string file){
        try{
            using(var f=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
            using(var r=new StreamReader(f,Encoding.UTF8)){if(f.Length>4194304)return "";return r.ReadToEnd();}
        }catch(IOException){return "";}catch(UnauthorizedAccessException){return "";}
    }
    static Map Read(string file){return Decode(Contents(file));}
    static Window w;static Grid root;static ListBox queue;
    static readonly ObservableCollection<Track> tracks=new ObservableCollection<Track>();
    static readonly string[] devices={"Auto","High","Low","Cpu","Int8"};
    static readonly string[] flags={"--auto","--gpu-high","--gpu-low","--cpu","--cpu-int8"};
    static readonly string[] modes={"auto","high","low","cpu","cpu-int8"};
    static readonly string[] hints={"优先使用 GPU，不可用时切换至 CPU 标准。","空闲显存 ≥ 10 GiB 的小文件可并行，批量转串行。","GPU 串行处理，适合显存有限或批量任务。","FP32 标准精度。可根据电脑负载调低线程数。","INT8 可能增加错译或漏译，重要内容请用标准版。"};
    static int cap=Math.Min(8,Math.Max(1,Environment.ProcessorCount)),threads=0;
    static bool busy,pausing,paused,progressSeen,translation,canPause;
    static string lastRaw="",phase="",outputDir="",err="",pendingOutput="",action="",lastJob="",progressStage="";
    static double percent;static int seenTrack=-1;
    static DispatcherTimer timer;static DateTime lastEta;static int etaSeconds=-1;
    static T C<T>(string name)where T:class{return (T)w.FindName(name);}
    static Button B(string n){return C<Button>(n);}
    static TextBlock T(string n){return C<TextBlock>(n);}
    static bool Opt(string name){return C<CheckBox>(name).IsChecked==true;}
    static int Mode(){for(int i=0;i<devices.Length;i++)if(C<RadioButton>(devices[i]).IsChecked==true)return i;return 0;}
    static void UI(Action a){if(w!=null&&!w.Dispatcher.HasShutdownStarted)w.Dispatcher.BeginInvoke(a);}
    static void On(string name,Action a){B(name).Click+=delegate{a();};}
    static string Bytes(long n){return n>=1073741824?String.Format("{0:0.00} GiB",n/1073741824.0):String.Format("{0:0.#} MiB",n/1048576.0);}
    static string Clock(int sec){return String.Format("{0:00}:{1:00}:{2:00}",sec/3600,sec/60%60,sec%60);}
    static void SetPhase(string label,string status){
        phase=label;T("Phase").Text=label;T("Status").Text=status;T("Status").ToolTip=status;
        T("Phase").Foreground=label=="异常"?Brushes.Firebrick:label=="完成"||label=="已跳过"||label=="就绪"?Brushes.Teal:(Brush)w.FindResource("V");
    }
    static void SetPct(double v){
        percent=Math.Max(0,Math.Min(100,v));
        T("Percent").Text=percent.ToString("0.#",CultureInfo.InvariantCulture)+"%";
        var bar=C<Border>("Bar");bar.Width=Math.Max(0,((Border)bar.Parent).ActualWidth*percent/100);
    }
    static void SetEta(int s){lastEta=DateTime.UtcNow;etaSeconds=s;TickEta();}
    static void TickEta(){
        int n=etaSeconds-(int)(DateTime.UtcNow-lastEta).TotalSeconds;
        T("ETA").Text=etaSeconds==0?"00:00:00":etaSeconds<0?(translation&&busy?"估算中":"--:--:--"):n<=0?"估算中":Clock(n);
    }
    static void Log(string s){
        if(String.IsNullOrWhiteSpace(s))return;
        var box=C<TextBox>("LogBox");
        if(box.Text.Length>60000)box.Text=box.Text.Substring(box.Text.Length-40000);
        box.AppendText(DateTime.Now.ToString("HH:mm:ss")+"  "+s+"\r\n");box.ScrollToEnd();
    }
    static void Error(string msg){
        SetPhase("异常",msg);Log(msg);SetEta(-1);
    }
    static void RefreshModes(){
        int id=Mode();bool cpu=id>=3;
        T("ModeHint").Text=hints[id];T("ModeHint").Foreground=id==4?Brushes.DarkOrange:(Brush)w.FindResource("Muted");
        T("Threads").Text=cpu&&threads!=0?threads+" 线程":"自动 ≤ "+cap;
        B("Minus").IsEnabled=!busy&&cpu&&(threads==0?cap:threads)>1;
        B("Plus").IsEnabled=!busy&&cpu&&threads>0&&threads<cap;
    }
    static void Controls(){
        foreach(var n in new[]{"AddFile","AddFolder","Clear","Check","Setup","Speed","ImportPrimary"})B(n).IsEnabled=!busy;
        foreach(var n in new[]{"Offline","Force","Names"})C<CheckBox>(n).IsEnabled=!busy;
        C<Grid>("ModePanel").IsEnabled=!busy;
        B("Start").IsEnabled=!busy;T("GoLabel").Text=busy?(translation?"翻译中":"检测中"):paused?"重新提交":"开始翻译";
        B("Pause").IsEnabled=busy&&translation&&canPause&&!pausing;
        T("PauseLabel").Text=pausing?"暂停中":"暂停";
        B("Resume").IsEnabled=!busy&&File.Exists(Work("last.json"));
        foreach(var tr in tracks)if(tr.Editable==busy){tr.Editable=!busy;tr.Refresh();}
        RefreshModes();FormatControls();
    }
    static void Recount(){
        int n=tracks.Count;
        for(int j=0;j<n;j++){tracks[j].Number=(j+1).ToString("00");tracks[j].Refresh();}
        T("Count").Text=n.ToString();T("Size").Text=n==0?"音频 LRC · 视频 SRT":Bytes(tracks.Sum(x=>x.Bytes));
        B("Clear").Visibility=queue.Visibility=n>0?Visibility.Visible:Visibility.Collapsed;
        C<Border>("DropZone").Visibility=n==0?Visibility.Visible:Visibility.Collapsed;
        T("Done").Text="0 / "+n+" 轨";
        SetPct(0);SetEta(-1);Controls();
    }
    static void Label(Track tr,string state){
        tr.Status=state;tr.Ink=state=="翻译中"?"#6347DF":state=="已完成"||state=="已复用"||state=="主译完成"?"#218673":"#7A7F9D";tr.Refresh();
    }
    static void Reset(){
        ClearPages();paused=false;outputDir=exportDir=savedChoice="";seenTrack=-1;
        foreach(var tr in tracks)Label(tr,"待翻译");
        Recount();SetPhase(tracks.Count==0?"待开始":"已就绪",tracks.Count==0?"添加音频或视频后即可开始翻译":"确认运行模式后开始，同一作品可批量处理");
    }
    static bool Video(string p){return Regex.IsMatch(Path.GetExtension(p),@"^\.(mp4|mkv|mov|webm|avi|m4v|ts|m2ts|flv|wmv|mpg|mpeg)$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);}
    static bool Audio(string p){return Video(p)||Regex.IsMatch(Path.GetExtension(p),@"^\.(mp3|wav|flac|m4a|ogg|opus)$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);}
    static string SortKey(string p){return Regex.Replace(Path.GetFileName(p),@"[0-9]+",m=>m.Value.PadLeft(24,'0'));}
    static void Add(IEnumerable<string> paths,bool replace=false){
        if(busy)return;
        var known=new HashSet<string>(replace?new string[0]:tracks.Select(x=>x.Full).ToArray(),StringComparer.OrdinalIgnoreCase);
        var list=new List<Track>();int ignored=0;
        foreach(string raw in paths){
            try{
                string p=Path.GetFullPath(raw);
                var files=Directory.Exists(p)?Directory.GetFiles(p).Where(Audio).OrderBy(SortKey,StringComparer.OrdinalIgnoreCase).ThenBy(x=>x).ToArray():new[]{p};
                if(files.Length==0)ignored++;
                foreach(var src in files){
                    var f=new FileInfo(src);
                    if(!f.Exists||!Audio(src)||f.Length==0||!known.Add(f.FullName)){ignored++;continue;}
                    list.Add(new Track{Full=f.FullName,Name=f.Name,Bytes=f.Length,Detail=f.Extension.TrimStart('.').ToUpperInvariant()+"   ·   "+Bytes(f.Length)+"   /   "+f.Directory.Name,Editable=true});
                }
            }catch(Exception ex){Log(ex.Message);ignored++;}
        }
        if(replace)tracks.Clear();
        foreach(var it in list)tracks.Add(it);
        if(list.Count>0||replace)Reset();
        if(ignored>0){
            string text="已忽略 "+ignored+" 项：重复、空文件或不支持的输入";Log(text);T("Status").Text=text;T("Status").ToolTip=text;
        }
        if(list.Count>0)Log("已添加 "+list.Count+" 条音轨。");
    }
    static void AcceptDrop(System.Windows.IDataObject data){
        string image=ImageDrop(data);
        if(image!=null){if(draft==null)EditTheme(theme.Copy());SelectPicture(image);return;}
        if(!busy&&draft==null&&data.GetDataPresent(DataFormats.FileDrop)){
            string[] a=data.GetData(DataFormats.FileDrop)as string[];if(a!=null)Add(a);
        }
    }
    static void Pick(){
        if(busy)return;
        var d=new Microsoft.Win32.OpenFileDialog{Multiselect=true,CheckFileExists=true,Title="选择音频或视频",Filter="音频和视频|*.mp3;*.wav;*.m4a;*.flac;*.ogg;*.opus;*.mp4;*.mkv;*.mov;*.webm;*.avi;*.m4v;*.ts;*.m2ts;*.flv;*.wmv;*.mpg;*.mpeg|视频|*.mp4;*.mkv;*.mov;*.webm;*.avi;*.m4v;*.ts;*.m2ts;*.flv;*.wmv;*.mpg;*.mpeg|音频|*.mp3;*.wav;*.m4a;*.flac;*.ogg;*.opus"};
        if(d.ShowDialog(w)==true)Add(d.FileNames);
    }
    static void Folder(){
        using(var d=new Forms.FolderBrowserDialog{Description="选择音频或视频文件夹（只读取顶层）",ShowNewFolderButton=false}){
            if(d.ShowDialog()==Forms.DialogResult.OK)Add(new[]{d.SelectedPath});
        }
    }
    static void ShowLog(bool on){C<Border>("Shade").Visibility=on?Visibility.Visible:Visibility.Collapsed;}
    static readonly string[] formats={"LRC","SRT","VTT","ASS","TXT"};
    static string exportDir="",savedChoice="";
    static string[] Chosen(){return formats.Where(x=>Opt("Fmt"+x)).ToArray();}
    static bool adjusting;
    static string[] audioChoice;
    static void FormatControls(){
        if(adjusting)return;
        bool videos=tracks.Any(x=>Video(x.Full));
        bool only=videos&&tracks.All(x=>Video(x.Full));
        if(only!=(audioChoice!=null)){
            adjusting=true;
            try{
                var next=only?new[]{"SRT"}:audioChoice;
                audioChoice=only?Chosen():null;
                foreach(var fmt in formats)C<CheckBox>("Fmt"+fmt).IsChecked=next.Contains(fmt);
            }finally{adjusting=false;}
        }
        T("FormatLabel").Text=only?"视频外挂字幕":videos?"音频输出格式":"输出格式";
        string chosen=String.Join("+",Chosen());
        bool has=chosen.Length!=0,available=!String.IsNullOrEmpty(outputDir)&&Directory.Exists(outputDir);
        C<StackPanel>("Formats").IsEnabled=!busy&&!only;
        B("Export").IsEnabled=!busy&&has&&available;
        B("Start").IsEnabled=!busy&&has;
        B("Resume").IsEnabled=!busy&&has&&File.Exists(Work("last.json"));
        T("FmtHint").Text=!has?"请至少选择一种格式":busy&&translation?"完成后自动导出":available?(chosen==savedChoice?"已导出所选格式":"无需重新翻译"):"翻译完成后自动导出";
        if(videos&&has)T("FmtHint").Text=only?"同名 SRT · 保留已有字幕":"视频另存同名 SRT";
        if(tracks.Count==0)T("Size").Text=has?"输出  ·  "+chosen.Replace("+"," + "):"待选择";
    }
    static void FormatChanged(object sender,RoutedEventArgs e){FormatControls();}
    static string AssTime(string stamp,bool end){
        long ms=TimeSpan.ParseExact(stamp,@"hh\:mm\:ss\.fff",CultureInfo.InvariantCulture).Ticks/10000;
        long c=(ms+(end?9:0))/10;
        return String.Format(CultureInfo.InvariantCulture,"{0}:{1:00}:{2:00}.{3:00}",c/360000,c/6000%60,c/100%60,c%100);
    }
    static byte[] RenderText(string format,string text){
        var b=new StringBuilder();
        if(format=="VTT")b.Append("WEBVTT\n\n");
        if(format=="ASS")b.Append("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 0\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Microsoft YaHei,54,&H00FFFFFF,&H000000FF,&H00101010,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,60,60,54,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n");
        text=text.Replace("\r","").Trim();
        if(text!="")foreach(string chunk in Regex.Split(text,@"\n[ \t]*\n+")){
            var m=Regex.Match(chunk,@"(?s)^\s*\d+\n(\d+:\d\d:\d\d[,.]\d{3})\s*-->\s*(\d+:\d\d:\d\d[,.]\d{3})\s*\n(.+)$");
            if(!m.Success)throw new FormatException("无法解析最终字幕，请检查 SRT。");
            string a=m.Groups[1].Value.Replace(',','.'),z=m.Groups[2].Value.Replace(',','.'),s=m.Groups[3].Value.Trim();
            if(format=="TXT")b.AppendLine(s.Replace('\n',' '));
            else if(format=="VTT")b.Append(a+" --> "+z+"\n"+s.Replace("&","&amp;").Replace("<","&lt;").Replace(">","&gt;")+"\n\n");
            else if(format=="ASS")b.Append("Dialogue: 0,"+AssTime(a,false)+","+AssTime(z,true)+@",Default,,0,0,0,,"+s.Replace("\\","＼").Replace("{","｛").Replace("}","｝").Replace("\n",@"\N")+"\n");
            else throw new InvalidOperationException("未知格式");
        }
        byte[] content=Encoding.UTF8.GetBytes(b.ToString());
        return format=="ASS"?Encoding.UTF8.GetPreamble().Concat(content).ToArray():content;
    }
    static void LocalDir(string dir){
        if((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)throw new IOException("不支持链接目录："+dir);
    }
    static string Deliver(string location,string[] selected){
        if(selected.Length==0||selected.Any(x=>!formats.Contains(x)))throw new ArgumentException("请先选择格式。");
        var folder=new DirectoryInfo(location);
        if(folder.Name!="111"||folder.Parent==null||folder.Parent.Parent==null||
          !String.Equals(folder.Parent.Parent.FullName,At("translations"),StringComparison.OrdinalIgnoreCase)||
          !Regex.IsMatch(folder.Parent.Name,@"^\d{8}_\d{6}_\d{6}$"))throw new IOException("未找到本机最终字幕目录。");
        LocalDir(folder.FullName);LocalDir(folder.Parent.FullName);LocalDir(folder.Parent.Parent.FullName);
        var tracksOut=folder.GetDirectories().Where(f=>Regex.IsMatch(f.Name,@"^\d{3,}$")).ToArray();
        if(tracksOut.Length==0||tracksOut.Length!=Num(Read(Path.Combine(location,"111.json")),"tracks"))throw new IOException("最终音轨数不完整。");
        var payload=new Dictionary<string,byte[]>(StringComparer.OrdinalIgnoreCase);
        var videoTracks=Get(Read(Path.Combine(location,"111.json")),"video_tracks").Split(',');
        foreach(var dir in tracksOut){
            LocalDir(dir.FullName);
            var files=dir.GetFiles("*.srt").Where(x=>x.Extension.Equals(".srt",StringComparison.OrdinalIgnoreCase)).ToArray();
            if(files.Length!=1)throw new IOException("缺失或重复字幕："+dir.Name);
            string srt=files[0].FullName;LocalDir(srt);
            string body=null;
            var actual=videoTracks.Contains(dir.Name)?new[]{"SRT"}:selected;
            foreach(var fmt in actual){
                string name=Path.ChangeExtension(files[0].Name,fmt.ToLowerInvariant());
                var relative=Path.Combine(dir.Name,name);
                if(fmt=="SRT"||fmt=="LRC"){
                    string input=Path.Combine(dir.FullName,name);LocalDir(input);
                    payload.Add(relative,File.ReadAllBytes(input));
                }else{
                    if(body==null)body=File.ReadAllText(srt,Encoding.UTF8);
                    payload.Add(relative,RenderText(fmt,body));
                }
            }
        }
        string root=At("字幕输出");Directory.CreateDirectory(root);LocalDir(root);
        var types=payload.Keys.Select(x=>Path.GetExtension(x).Substring(1).ToUpperInvariant()).Distinct().ToArray();
        string prefix=Path.Combine(root,folder.Parent.Name+"_"+String.Join("+",formats.Where(types.Contains)));
        string dest=prefix;
        for(int n=2;Directory.Exists(dest)||File.Exists(dest);n++){
            if(Directory.Exists(dest)){
                LocalDir(dest);
                string[] sub=Directory.GetDirectories(dest);
                if(sub.Length==tracksOut.Length&&Directory.GetFiles(dest).Length==0&&sub.All(d=>(File.GetAttributes(d)&FileAttributes.ReparsePoint)==0&&Directory.GetDirectories(d).Length==0)&&
                   sub.Sum(d=>Directory.GetFiles(d).Length)==payload.Count&&payload.All(pair=>{
                      string f=Path.Combine(dest,pair.Key);
                      return File.Exists(f)&&(File.GetAttributes(f)&FileAttributes.ReparsePoint)==0&&new FileInfo(f).Length==pair.Value.Length&&File.ReadAllBytes(f).SequenceEqual(pair.Value);
                   }))return dest;
            }
            dest=prefix+"_"+n;
        }
        string tmp=Path.Combine(root,".writing-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(tmp);
        try{
            foreach(var row in payload){
                string file=Path.Combine(tmp,row.Key);
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                using(var f=new FileStream(file,FileMode.CreateNew,FileAccess.Write))f.Write(row.Value,0,row.Value.Length);
            }
            Directory.Move(tmp,dest);return dest;
        }finally{
            if(Directory.Exists(tmp))try{
                foreach(string k in payload.Keys)File.Delete(Path.Combine(tmp,k));
                foreach(var dir in tracksOut)if(Directory.Exists(Path.Combine(tmp,dir.Name)))Directory.Delete(Path.Combine(tmp,dir.Name));
                Directory.Delete(tmp);
            }catch(IOException){}
        }
    }
    static void ExportBatch(){
        if(busy||String.IsNullOrEmpty(outputDir))return;
        var selection=Chosen();
        if(selection.Length==0){FormatControls();return;}
        try{
            exportDir=Deliver(outputDir,selection);savedChoice=String.Join("+",selection);
            string msg=Get(Read(Path.Combine(outputDir,"111.json")),"video_tracks")!=""?"视频 SRT 已导出，点击「打开输出目录」查看":"已导出 "+savedChoice.Replace("+"," + ")+"，点击「打开输出目录」查看";
            T("Status").Text=msg;T("Status").ToolTip=exportDir;Log(msg+"："+exportDir);
        }catch(Exception ex){
            savedChoice="";exportDir="";T("Status").Text="导出失败，可重新导出："+ex.Message;
            T("Status").ToolTip=ex.Message;Log(T("Status").Text);
        }
        FormatControls();
    }
    static void OpenOutput(){
        try{
            string basePath=Path.GetFullPath(At("字幕输出"));
            string p=String.IsNullOrEmpty(exportDir)?basePath:Path.GetFullPath(exportDir);
            if(!Directory.Exists(p)||!p.StartsWith(basePath+"\\",StringComparison.OrdinalIgnoreCase))p=basePath;
            Directory.CreateDirectory(p);
            Process.Start(new ProcessStartInfo{FileName=p,UseShellExecute=true});
        }catch(Exception e){Log(e.Message);ShowLog(true);}
    }

    static string[] LastFiles(Map d){
        var list=d==null?null:d.ContainsKey("files")?d["files"]as System.Collections.IEnumerable:null;
        if(list==null||list is string)return new string[0];
        return list.Cast<object>().Select(o=>o as string).Where(o=>o!=null).ToArray();
    }
    static bool Restore(bool automatic){
        Map last=Read(Work("last.json"));var f=LastFiles(last);
        if(f.Length==0||!f.All(File.Exists)){
            if(!automatic)Error("上次音轨缺失或已移动，请重新添加。");
            return false;
        }
        string profile=Get(last,"profile","auto");
        int id=Array.IndexOf(modes,profile); if(id<0){Error("历史模式无法识别");return false;}
        Add(f,true);
        if(tracks.Count!=f.Length){Error("上次音轨无法读取，请重新添加。");return false;}
        C<RadioButton>(devices[id]).IsChecked=true;threads=Num(last,"threads");RefreshModes();
        C<CheckBox>("Names").IsChecked=Get(last,"names")=="on";
        C<CheckBox>("Force").IsChecked=false;return true;
    }
    const string Marker="@@HC147@@";
    class PageData {
        public int ms,pos;
        public bool ready,final;
        public ObservableCollection<object> rows=new ObservableCollection<object>();
        public void Add(string time,string caption){
            if(!String.IsNullOrWhiteSpace(caption))rows.Add(new {Index="#"+(rows.Count+1).ToString("000"),Timing=time,Caption=caption.Trim()});
        }
    }
    static ListBox lines;
    static int showing,active;
    static bool finished;
    static Dictionary<int,PageData> pages=new Dictionary<int,PageData>();
    static PageData Page(int i){PageData p;if(!pages.TryGetValue(i,out p))pages[i]=p=new PageData();return p;}
    static void Panel(bool on){
        C<Border>("LiveCard").Visibility=on?Visibility.Visible:Visibility.Collapsed;
        C<Border>("FilesCard").Visibility=on?Visibility.Collapsed:Visibility.Visible;
        B("ShowLive").Visibility=showing>0?Visibility.Visible:Visibility.Collapsed;
    }
    static void ClearPages(){
        showing=active=0;finished=false;lines.ItemsSource=null;pages.Clear();Panel(false);
    }
    static string Stamp(int t){return Clock(t/1000)+"."+(t%1000).ToString("000");}
    static void FinalText(int id,PageData p){
        if(p.final)return;
        try{
            var path=Path.GetFullPath(Path.Combine(outputDir,id.ToString("000"),Path.GetFileNameWithoutExtension(tracks[id-1].Full)+".srt"));
            if(!path.StartsWith(At("translations")+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new IOException("字幕路径不在输出目录内");
            string text=File.ReadAllText(path,Encoding.UTF8).Replace("\r","").Trim();
            var clean=new PageData();
            if(text!="")foreach(var chunk in Regex.Split(text,@"\n[ \t]*\n+")){
                var m=Regex.Match(chunk,@"(?s)^\s*\d+\n(\d+:\d\d:\d\d[,.]\d{3})\s*-->\s*(\d+:\d\d:\d\d[,.]\d{3})\s*\n(.+)$");
                if(!m.Success)throw new FormatException("字幕格式不匹配");
                clean.Add((m.Groups[1].Value+"  →  "+m.Groups[2].Value).Replace(',','.'),m.Groups[3].Value);
            }
            p.rows=clean.rows;p.final=p.ready=true;p.pos=p.ms;
        }catch(Exception ex){Log("第 "+id+" 轨最终字幕未载入："+ex.Message);}
    }
    static void ViewTrack(int id,bool focus){
        if(id<1||id>tracks.Count)return;
        showing=id;PageData p=Page(id);
        if(finished&&!p.final)FinalText(id,p);
        if(lines.ItemsSource!=p.rows)lines.ItemsSource=p.rows;
        T("CaptionBadge").Text=p.final?"最终字幕":finished?"预览 · 请核对输出":p.ready?"主译完成":p.rows.Count!=0?"解码预览":"等待字幕";
        T("LiveName").Text=tracks[id-1].Name;T("LiveName").ToolTip=tracks[id-1].Full;
        T("LiveTime").Text=p.ms>0?Clock(p.pos/1000)+" / "+Clock(p.ms/1000):"";
        string state=finished?(p.final?"已完成":"未载入"):id==active?phase:p.ready?"主译完成":"等待中";
        T("LiveStage").Text=String.Format("第 {0} / {1} 轨    ·    {2}    ·    {3} 句{4}",id,tracks.Count,state,p.rows.Count,finished||p.rows.Count==0?"":"    ·    校对后以最终字幕为准");
        T("LiveEmpty").Text=p.rows.Count>0?"":finished&&!p.final?"无法读取，请打开输出目录":p.ready?"本轨没有输出对白":state=="异常"?"任务中断，请检查日志":"等待解码器返回译文…";
        B("LivePrev").IsEnabled=id>1;B("LiveNext").IsEnabled=id<tracks.Count;
        if(focus&&p.rows.Count>0){
            lines.SelectedIndex=Opt("Follow")?p.rows.Count-1:0;lines.ScrollIntoView(lines.SelectedItem);
        }
    }
    static void Step(int inc){
        C<CheckBox>("Follow").IsChecked=false;ViewTrack(showing+inc,true);
    }
    static void StartPages(){
        ClearPages();active=1;ViewTrack(1,false);Panel(true);C<CheckBox>("Follow").IsChecked=true;
    }
    static void Caption(PageData p,Map d){
        int a=Math.Max(0,Num(d,"start")),b=Num(d,"end");
        if(b<=a)return;
        p.Add(Stamp(a)+"  →  "+Stamp(b),Get(d,"text"));p.pos=Math.Max(p.pos,b);
    }
    static string statusSession="";
    static bool statusStream;
    static Map RecentStatus(){
        var primary=Read(Work("progress.json"));
        var backup=Read(Work("progress.aux.json"));
        long a,b;
        if(!Int64.TryParse(Get(primary,"stamp_ns"),out a))a=0;
        if(Int64.TryParse(Get(backup,"stamp_ns"),out b)&&b>a)return backup;
        return primary;
    }
    static void LiveEvent(Map d){
        if(!translation||d==null)return;
        if(Get(d,"kind")=="progress"){
            object value;
            if(statusSession.Length==0||Get(d,"session")!=statusSession||!d.TryGetValue("status",out value))return;
            var status=value as Map;
            if(status==null||Num(status,"total")!=tracks.Count||Get(status,"stage")=="")return;
            statusStream=true;Paint(status);return;
        }
        int id=Num(d,"track");if(id<1||id>tracks.Count)return;
        var p=Page(id);string kind=Get(d,"kind");bool cache=kind=="cached";
        if(!cache)active=id;
        p.ms=Num(d,"total",p.ms);
        if(kind=="begin"){p.rows.Clear();p.ready=false;p.pos=0;}
        else if(kind=="cue"){Caption(p,d);int tenths=Num(d,"progress10");if(tenths>0)SetPct(Math.Max(percent,Math.Min(95,tenths/10.0)));}
        else if(kind=="position")p.pos=Math.Max(p.pos,Num(d,"end"));
        else if(kind=="track"||cache){
            object a;if(!d.TryGetValue("rows",out a)||!(a is System.Collections.IEnumerable))return;
            p.rows=new ObservableCollection<object>();
            foreach(object row in (System.Collections.IEnumerable)a)if(row is Map)Caption(p,(Map)row);
            p.ready=true;p.pos=p.ms;
        }else return;
        if(p.ms>0)p.pos=Math.Min(p.pos,p.ms);
        if(showing==id||(!cache&&Opt("Follow")))ViewTrack(id,Opt("Follow")&&kind!="position");
#if VERIFY
        if(kind=="cue"&&p.rows.Count>0&&!sawPreview){sawPreview=true;Snap("realtime");}
#endif
    }
    static void Paint(Map d,bool restored=false){
        if(d==null)return;
        string stage=Get(d,"stage");int done=Num(d,"completed"),total=Num(d,"total"),cur=Num(d,"track");
        if(total!=tracks.Count||total<1||stage=="")return;
        bool complete=stage=="完成"||stage=="已跳过";
        bool stopped=restored||stage=="已暂停"||stage=="中断待恢复";
        progressSeen=true;progressStage=stage;lastJob=Get(d,"job");
        canPause=!stopped&&(stage=="准备模型"||stage=="翻译中"||stage=="已存检查点");
        double pc;Double.TryParse(Get(d,"percent"),NumberStyles.Float,CultureInfo.InvariantCulture,out pc);
        SetPct(!stopped&&stage=="翻译中"?Math.Max(pc,percent):pc);SetEta(stopped?-1:Num(d,"eta_seconds",-1));T("Done").Text=done+" / "+total+" 轨";
        if(complete){
            outputDir=Get(d,"output");SetPhase(stage,stage=="已跳过"?"字幕已校验，直接使用上次结果":"字幕已生成，可打开输出目录查看");
        }else if(stopped){
            paused=true;SetPhase("待继续","已保存 "+done+" 轨主译，点击“继续上次”恢复");
        }else if(cur>0 && cur<=tracks.Count){
            SetPhase(pausing?"正在暂停":stage,pausing?"正在等待当前分段结束…":("第 "+cur+" 轨  ·  "+tracks[cur-1].Name));
        }else SetPhase(pausing?"正在暂停":stage,stage=="写入字幕"?"正在写入字幕…":stage=="统一姓名并写入字幕"?"正在统一同一作品的姓名并校验字幕…":"按音轨保存进度，中断后可继续");
        for(int i=0;i<total;i++){
            string state=complete?(stage=="已跳过"?"已复用":"已完成"):done==total?"主译完成":
                (cur==i+1&&stage=="翻译中"&&!stopped)?"翻译中":(cur>0&&i<cur-1&&i<done)?"已处理":(stage=="已存检查点"&&cur==i+1)?"主译完成":stopped?"待继续":"待处理";
            if(tracks[i].Status!=state)Label(tracks[i],state);
        }
        if(showing>0){
            if(cur>0&&cur<=total&&!stopped)active=cur;
            ViewTrack(Opt("Follow")?active:showing,false);
        }
        if(cur>0&&cur<=total&&cur!=seenTrack){queue.ScrollIntoView(tracks[cur-1]);seenTrack=cur;}
        Controls();
    }
    static void Poll(){
        if(!busy||!translation||statusStream)return;
        string raw=Contents(Work("progress.json"));
        if(!String.IsNullOrEmpty(raw)&&raw!=lastRaw){
            Map d=Decode(raw);
            if(d!=null){lastRaw=raw;Paint(d);}
        }
    }
    static ProcessStartInfo Backend(IEnumerable<string> flagsIn){
        var a=new List<string>{"-I","-B","-X","utf8","-u",At(@"app\launch147.py")};
        a.AddRange(flagsIn);
        string py=At(@"runtime\asr\python.exe");
        
        if(!File.Exists(py)||!File.Exists(a[5]))throw new IOException("缺少运行库或启动脚本。请完整解压，源码版请先运行 setup.cmd。");
        string line=String.Join(" ",a.ConvertAll(Quote).ToArray());
        if(line.Length+py.Length>30000)throw new IOException("路径总长度过长，请分批添加。");
        var p=new ProcessStartInfo(py,line){WorkingDirectory=Root,UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
        foreach(string k in new[]{"VIRTUAL_ENV","PYTHONHOME","PYTHONPATH"})p.EnvironmentVariables.Remove(k);
        p.EnvironmentVariables["PATH"]=Environment.SystemDirectory+";"+Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        p.EnvironmentVariables["HF_HUB_OFFLINE"]="1";p.EnvironmentVariables["HF_HUB_DISABLE_TELEMETRY"]="1";p.EnvironmentVariables["TRANSFORMERS_OFFLINE"]="1";
        p.EnvironmentVariables.Remove("STUDIO_STATUS_ID");
        if(translation)p.EnvironmentVariables["STUDIO_STATUS_ID"]=statusSession;
        p.EnvironmentVariables.Remove("STUDIO_P75_FILE");
        if(selectedP75!="")p.EnvironmentVariables["STUDIO_P75_FILE"]=selectedP75;
        return p;
    }
    static void Line(string s,bool error){
        if(String.IsNullOrWhiteSpace(s))return;
        s=s.Trim();
        int marker=s.IndexOf(Marker,StringComparison.Ordinal);
        if(marker>=0){LiveEvent(Decode(s.Substring(marker+Marker.Length)));return;}
        if(s.StartsWith("网络｜@@NET161|"))s=s.Substring(3);
        if(s.StartsWith("@@NET161|")){ShowBytes(s);return;}
        if(s.StartsWith("加载中｜")||s.StartsWith("加载 ")){EndMeter();SetPhase("加载模型",s.Replace("加载中｜",""));Log(s);return;}
        if(transferring){
            if(s.StartsWith("配置｜依赖 ")||s.StartsWith("网络｜")){Log(s);return;}
            EndMeter();
        }
        if(s.StartsWith("VAD进度")||s.StartsWith("VAD Progress"))return;
        Log(s);
        if(error)err=s;
        if(s.StartsWith("网络｜")||s.StartsWith("配置｜")||s.StartsWith("正在配置 P75")||s.StartsWith("正在下载指定")||s.StartsWith("正在从")||s.StartsWith("正在校验并")){SetPhase("配置中",s.Replace("配置｜",""));return;}
        if(s.StartsWith("运行方式：")){T("ModeBadge").Text=s.Contains("高显存")?"GPU · 高显存":s.Contains("低显存")?"GPU · 串行":"CPU · 多线程";}
        if(s.StartsWith("CPU 主译："))T("ModeBadge").Text=s.Contains("INT8")?"CPU · INT8":"CPU · FP32";
        if(s.StartsWith("主译模型：")||s.StartsWith("正在下载模型："))T("Status").Text=s;
        if(s.StartsWith("本次输出："))pendingOutput=s.Substring(5).Trim();
        if(!progressSeen&&busy&&(s.StartsWith("正在")||s.StartsWith("首次配置")||s.StartsWith("核对")||s.StartsWith("模型校验")||s.StartsWith("继续上次"))) SetPhase("准备中",s);
    }
    const string Integrity="bbf8024034081119f195ac2497a732a63cdae0ad40c3cb4f17ea9863e8abe640";
    static string selectedP75="";
    static string Digest(string file){
        using(var sha=System.Security.Cryptography.SHA256.Create())
        using(var s=File.OpenRead(file))return BitConverter.ToString(sha.ComputeHash(s)).Replace("-","").ToLowerInvariant();
    }
    static void CheckFiles(){
        string manifest=At(@"tools\integrity.json");
        if(!File.Exists(manifest)||Digest(manifest)!=Integrity)throw new IOException("安装清单异常，请完整解压轻量包。");
        foreach(var kv in Read(manifest)){
            string file=At(kv.Key);
            if(!File.Exists(file)||Digest(file)!=(string)kv.Value)throw new IOException("启动文件缺失或变更："+kv.Key);
        }
    }
    static void EnsureLocal(string path){
        var info=new DirectoryInfo(path);
        while(info!=null){
            if(info.Exists&&(info.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("安装路径不能含链接："+info.Name);
            if(info.FullName.Equals(Root,StringComparison.OrdinalIgnoreCase))return;
            info=info.Parent;
        }
        throw new IOException("安装目录超出范围");
    }
    static System.Net.HttpWebRequest Https(Uri uri,bool test){
        if(uri.Scheme!="https"||uri.Port!=443||!new[]{"www.python.org","mirrors.tuna.tsinghua.edu.cn","repo.huaweicloud.com"}.Contains(uri.Host))throw new IOException("非白名单 Python 源");
        System.Net.ServicePointManager.SecurityProtocol=System.Net.SecurityProtocolType.Tls12;
        var r=(System.Net.HttpWebRequest)System.Net.WebRequest.Create(uri);
        var proxy=Environment.GetEnvironmentVariable("HTTPS_PROXY");
        Uri p;
        if(!String.IsNullOrEmpty(proxy)&&String.IsNullOrEmpty(Environment.GetEnvironmentVariable("NO_PROXY"))&&Uri.TryCreate(proxy,UriKind.Absolute,out p)&&p.Scheme=="http"&&p.UserInfo=="")r.Proxy=new System.Net.WebProxy(p);
        r.AllowAutoRedirect=false;r.Timeout=r.ReadWriteTimeout=test?7500:45000;
        r.UserAgent="Faster-Whisper-ASMR-Studio/0.1.0-rc.2";
        if(test)r.AddRange(0,65535);return r;
    }
    static Uri[] PythonRoutes(Map seed,Action<string> line){
        string path="/3.14.4/"+Get(seed,"file");
        var urls=new[]{new Uri(Get(seed,"url")),new Uri("https://mirrors.tuna.tsinghua.edu.cn/python"+path),new Uri("https://repo.huaweicloud.com/python"+path)};
        var ms=new long[urls.Length];
        System.Threading.Tasks.Parallel.For(0,urls.Length,i=>{
            var sw=Stopwatch.StartNew();
            try{
                using(var response=(System.Net.HttpWebResponse)Https(urls[i],true).GetResponse())
                using(var input=response.GetResponseStream())
                using(var sha=System.Security.Cryptography.SHA256.Create()){
                    int n,off=0;var bytes=new byte[65536];
                    while(off<bytes.Length&&(n=input.Read(bytes,off,bytes.Length-off))>0)off+=n;
                    if(off!=65536||BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","").ToLowerInvariant()!="35d2390d2464dabf8ffe11bda40e2ee037d34d6b1212235a0463a933933b40de")throw new IOException();
                    ms[i]=Math.Max(1,sw.ElapsedMilliseconds);
                }
            }catch{ms[i]=Int64.MaxValue;}
        });
        for(int i=0;i<urls.Length;i++)line("网络｜Python · "+urls[i].Host+"  "+(ms[i]==Int64.MaxValue?"不可用":ms[i]+" ms · "+(64000/ms[i])+" KiB/s"));
        var sorted=urls.OrderBy(u=>ms[Array.IndexOf(urls,u)]).ToList();
        if(ms[0]!=Int64.MaxValue&&ms[0]<=ms.Min()*1.25){sorted.Remove(urls[0]);sorted.Insert(0,urls[0]);}
        return sorted.ToArray();
    }
    static int NetworkTest(Action<string> line){
        try{
            EnsureLocal(At("work"));Directory.CreateDirectory(At("work"));
            using(var guard=new FileStream(At(@"work\bootstrap.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)){
                CheckFiles();
                var seed=(Map)Read(At(@"tools\packages.lock.json"))["seed"];
                PythonRoutes(seed,line);
                if(!File.Exists(At(@"work\seed\python.exe"))){line("尚未安装隔离环境，目前仅测试 Python 源。");return 0;}
                var proc=new ProcessStartInfo(Seed(true,true,line),"-I -B -X utf8 -u "+Quote(At(@"scripts\network153.py"))){
                    WorkingDirectory=Root,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8
                };
                using(var x=Process.Start(proc)){
                    string row;while((row=x.StandardOutput.ReadLine())!=null)line(row);
                    x.WaitForExit();return x.ExitCode;
                }
            }
        }catch(Exception e){line("网络检测失败："+e.Message);return 2;}
    }
    static void SpeedTest(){
        if(busy)return;
        ShowLog(true);
        if(Opt("Offline")){Log("仅离线运行已开启，未发送任何测速请求。");return;}
        Log("正在测试公开源和镜像 · 数据量每项 64 KiB，不测试私人 P75 地址。");
        busy=true;Controls();T("GoLabel").Text="测速中";
        ThreadPool.QueueUserWorkItem(delegate{
            int code=NetworkTest(message=>UI(()=>Log(message)));
            UI(delegate{busy=false;Controls();Log(code==0?"测速完成。联网安装会再次按实际网络选源。":"测速没有完成。");});
        });
    }
    static string Seed(bool offline,bool check,Action<string> line){
        CheckFiles();
        var seed=(Map)Read(At(@"tools\packages.lock.json"))["seed"];
        string dir=At(@"work\seed"),exe=Path.Combine(dir,"python.exe");
        var entries=(Map)seed["files"];
        EnsureLocal(dir);
        if(Directory.Exists(dir)&&Directory.GetFileSystemEntries(dir).Length==entries.Count&&
            entries.All(kv=>File.Exists(Path.Combine(dir,kv.Key))&&Digest(Path.Combine(dir,kv.Key))==(string)kv.Value))return exe;
        if(check)throw new IOException("本机未配置，点击配置与修复。");
        var cache=At(@"work\packages");EnsureLocal(cache);Directory.CreateDirectory(cache);
        string zip=Path.Combine(cache,Get(seed,"file"));
        if(!File.Exists(zip)||Digest(zip)!=Get(seed,"sha256")){
            if(offline)throw new IOException("离线缓存缺少 Python，取消仅离线运行后重试。");
            line("配置｜下载隔离版 Python · 约 12 MB");
            bool obtained=false;
            var origins=PythonRoutes(seed,line);int attempt=0;
            foreach(var uri in origins){attempt++;
                string tmp=zip+"."+Guid.NewGuid().ToString("N")+".part";
                try{
                line("配置｜下载 Python · "+uri.Host);
                var req=Https(uri,false);
                using(var response=(System.Net.HttpWebResponse)req.GetResponse())
                using(var input=response.GetResponseStream())
                using(var output=File.Open(tmp,FileMode.CreateNew,FileAccess.Write)){
                    if(response.StatusCode!=System.Net.HttpStatusCode.OK)throw new IOException("Python 来源异常");
                    Pump(input,output,Num(seed,"bytes"),"Python",line,attempt<origins.Length);
                }
                if(Digest(tmp)!=Get(seed,"sha256"))throw new IOException("Python SHA-256 不匹配，未安装。");
                if(File.Exists(zip))File.Replace(tmp,zip,null);else File.Move(tmp,zip);
                obtained=true;break;
                }catch(Exception){line("网络｜"+uri.Host+" 下载失败或文件校验失败，尝试下一来源");}
                finally{if(File.Exists(tmp))File.Delete(tmp);}
            }
            if(!obtained)throw new IOException("Python 所有来源都不可用，请检查网络或准备离线缓存。");

        }
        string stage=At(@"work\fresh-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(stage);
        using(var z=System.IO.Compression.ZipFile.OpenRead(zip)){
            if(z.Entries.Count!=entries.Count)throw new IOException("Python 清单不匹配");
            foreach(var entry in z.Entries){
                if(entry.Name!=entry.FullName||!entries.ContainsKey(entry.Name))throw new IOException("Python 文件名异常");
                var target=Path.Combine(stage,entry.Name);
                using(var inp=entry.Open())using(var file=File.Open(target,FileMode.CreateNew))inp.CopyTo(file);
                if(Digest(target)!=(string)entries[entry.Name])throw new IOException("Python 解压校验失败");
            }
        }
        if(Directory.Exists(dir))Directory.Move(dir,dir+"-quarantine-"+Guid.NewGuid().ToString("N"));
        Directory.Move(stage,dir);return exe;
    }
    static void Prepare(IList<string> args,Action<string> line){
        if(!Environment.Is64BitOperatingSystem)throw new IOException("请使用 64 位 Windows。");
        EnsureLocal(At("work"));Directory.CreateDirectory(At("work"));
        using(var guard=new FileStream(At(@"work\bootstrap.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)){
            bool check=args.Contains("--check"),offline=check||args.Contains("--offline");
            string mode=(args.Contains("--cpu")||args.Contains("--cpu-int8"))?"cpu":(args.Contains("--gpu-high")||args.Contains("--gpu-low"))?"gpu":"auto";
            if(args.Contains("--resume")){
                string last=Get(Read(Work("last.json")),"profile");
                mode=last.StartsWith("cpu")?"cpu":last=="high"||last=="low"?"gpu":"auto";
            }
            line("配置｜检测设备、磁盘和本机依赖…");
            if(!check)Gate(offline,args.Contains("--setup"),line);
            var seed=Seed(offline,check,line);
            var p=new ProcessStartInfo(seed,"-I -B -X utf8 -u "+Quote(At(@"tools\prepare.py"))+" "+mode+(offline?" --offline":"")+(check?" --check":"")+(args.Contains("--setup")?" --setup":"")){
                WorkingDirectory=Root,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            p.EnvironmentVariables["PATH"]=Environment.SystemDirectory+";"+Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            p.EnvironmentVariables["HF_HUB_OFFLINE"]="1";p.EnvironmentVariables["TRANSFORMERS_OFFLINE"]="1";
            string lastError="";
            using(var x=new Process{StartInfo=p}){
                x.ErrorDataReceived+=delegate(object o,DataReceivedEventArgs a){if(!String.IsNullOrWhiteSpace(a.Data)){lastError=a.Data;line(a.Data);}};
                x.Start();x.BeginErrorReadLine();
                string s;while((s=x.StandardOutput.ReadLine())!=null)line(s);
                x.WaitForExit();if(x.ExitCode!=0)throw new IOException(lastError==""?"依赖安装失败，请查看日志。":lastError);
            }
        }
    }
    const long ModelBytes=3086913037L;
    const string ModelPin="5eaa41da29354a746a812228c2420cc9c4a183a60bb075bc654ec212b7bf8f3e";
    static string Amount(long n){
        return (n>=1073741824?n/1073741824.0:n>=1048576?n/1048576.0:n/1024.0).ToString("0.0",CultureInfo.InvariantCulture)+(n>=1073741824?" GiB":n>=1048576?" MiB":" KiB");
    }
    static bool transferring;
    static void ShowBytes(string row){
        var a=row.Split('|');long n,total,rate;
        if(a.Length!=5||!long.TryParse(a[2],out n)||!long.TryParse(a[3],out total)||!long.TryParse(a[4],out rate)||total<1||n<0||n>total)return;
        transferring=true;SetPct(100.0*n/total);
        SetPhase(a[1],Amount(n)+" / "+Amount(total)+"   ·   "+(rate>0?Amount(rate)+"/s":"测速中…"));
        T("Done").Text="本阶段";
        SetEta(n==total?0:rate>0?(int)Math.Min(359999,Math.Ceiling((total-n)/(double)rate)):-1);
    }
    static void EndMeter(){
        if(!transferring)return;
        transferring=false;SetPct(0);SetEta(-1);T("Done").Text="0 / "+tracks.Count+" 轨";
    }
    static void Pump(Stream input,Stream output,long total,string name,Action<string> line,bool watch){
        var clock=Stopwatch.StartNew();long n=0,previous=0,ms=0;var buf=new byte[131072];int read;
        line("@@NET161|"+name+"|0|"+total+"|0");
        while((read=input.Read(buf,0,buf.Length))>0){
            n+=read;if(n>total)throw new IOException("文件超过预期大小");
            output.Write(buf,0,read);long now=clock.ElapsedMilliseconds;
            if(now-ms>=450||n==total){
                line("@@NET161|"+name+"|"+n+"|"+total+"|"+((n-previous)*1000/Math.Max(1,now-ms)));
                if(watch&&now>10000&&n*1000/now<262144&&total-n>4194304)throw new IOException("持续低速");
                ms=now;previous=n;
            }
        }
        if(n!=total)throw new IOException("文件长度不符");
    }
    static void Stage(Stream input,string file,Action<string> line,string stage,bool canSwitch){
        string tmp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
        try{
            using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None,262144))
                Pump(input,output,ModelBytes,stage,line,canSwitch);
            line("配置｜校验 P75 SHA-256…");
            if(Digest(tmp)!=ModelPin)throw new IOException("P75 SHA-256 不匹配");
            if(File.Exists(file))File.Replace(tmp,file,null);else File.Move(tmp,file);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
    static string[] PublicSources(){
        var p=At("P75.public.txt");
        if(!File.Exists(p))return new string[0];
        if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0||new FileInfo(p).Length>16384)throw new IOException("P75 公共配置异常");
        var sources=File.ReadAllLines(p).Select(x=>x.Trim()).Where(x=>x!=""&&!x.StartsWith("#")).ToArray();
        if(sources.Length>5)throw new IOException("P75 公共来源过多");
        foreach(var text in sources){
            Uri u;
            if(text.Length>2048||!text.StartsWith("https://",StringComparison.Ordinal)||!Uri.TryCreate(text,UriKind.Absolute,out u)||u.Host==""||u.UserInfo!=""||u.Query!=""||u.Fragment!="")
                throw new IOException("P75 公共来源只允许无凭证 HTTPS 直链");
        }
        return sources;
    }
    static void FetchModel(Uri u,string dst,Action<string> line,bool more){
        // P75 is fetched before the Python bootstrap sets the protocol.
        System.Net.ServicePointManager.SecurityProtocol=System.Net.SecurityProtocolType.Tls12;
        bool local=u.Scheme=="http"&&u.Host=="127.0.0.1";
        for(int i=0;i<6;i++){
            if((!local&&u.Scheme!="https")||u.UserInfo!=""||u.Fragment!="")throw new IOException("P75 链接不安全");
            var req=(System.Net.HttpWebRequest)System.Net.WebRequest.Create(u);
            req.AllowAutoRedirect=false;req.Timeout=req.ReadWriteTimeout=30000;
            if(local||u.IsLoopback)req.Proxy=null;
            else {
                var proxy=Environment.GetEnvironmentVariable("HTTPS_PROXY");Uri p;
                if(!String.IsNullOrEmpty(proxy)&&String.IsNullOrEmpty(Environment.GetEnvironmentVariable("NO_PROXY"))&&Uri.TryCreate(proxy,UriKind.Absolute,out p)&&p.Scheme=="http"&&p.UserInfo=="")req.Proxy=new System.Net.WebProxy(p);
            }
            using(var res=(System.Net.HttpWebResponse)req.GetResponse()){
                int code=(int)res.StatusCode;
                if(code==301||code==302||code==303||code==307||code==308){
                    Uri next;
                    if(local||!Uri.TryCreate(u,res.Headers["Location"],out next)||next.Scheme!="https"||next.UserInfo!=""||next.Fragment!=""||(!u.IsLoopback&&next.IsLoopback))throw new IOException("拒绝 P75 非安全跳转");
                    u=next;continue;
                }
                if(code!=200||(res.ContentLength>=0&&res.ContentLength!=ModelBytes))throw new IOException("模型长度不匹配");
                using(var input=res.GetResponseStream())Stage(input,dst,line,"P75 下载",more);
                return;
            }
        }
        throw new IOException("P75 跳转过多");
    }
    static void Gate(bool offline,bool setup,Action<string> line){
        CheckFiles();
        string dst=At(@"models\direct\model.bin");var dir=Path.GetDirectoryName(dst);
        EnsureLocal(dir);
        if(File.Exists(dst)){
            if((File.GetAttributes(dst)&FileAttributes.ReparsePoint)!=0)throw new IOException("P75 目标不能是链接");
            if(!setup&&selectedP75==""&&File.Exists(Work("environment.json"))&&File.Exists(At(@"runtime\installed.json"))&&new FileInfo(dst).Length==ModelBytes)return;
            line("配置｜优先核对现有 P75…");
            if(selectedP75==""&&new FileInfo(dst).Length==ModelBytes&&Digest(dst)==ModelPin)return;
        }
        if(!HasSource())throw new IOException("未找到 P75。请先导入配套 model.bin，尚未下载依赖。");
        if(new DriveInfo(Path.GetPathRoot(dst)).AvailableFreeSpace<ModelBytes+67108864)throw new IOException("导入 P75 需要至少 3 GiB 空间。");
        Directory.CreateDirectory(dir);EnsureLocal(dir);
        var list=new List<string>();
        if(selectedP75!="")list.Add(selectedP75);
        else if(File.Exists(At("P75.source"))){
            var cfg=At("P75.source");
            if(new FileInfo(cfg).Length>65536||(File.GetAttributes(cfg)&FileAttributes.ReparsePoint)!=0)throw new IOException("请检查 P75.source");
            list.AddRange(File.ReadAllLines(cfg).Select(x=>x.Trim()).Where(x=>x!=""));
            if(list.Count>5||list.Any(x=>x.Length>2048))throw new IOException("P75.source 最多五条来源");
        }
        if(list.Count==0)list.AddRange(new[]{"P75.bin",@"..\P75.bin","model.bin"}.Select(At).Where(File.Exists));
        if(list.Count==0&&!offline&&!File.Exists(At("P75.source")))list.AddRange(PublicSources());
        for(int i=0;i<list.Count;i++){
            string src=list[i];
            try{
                Uri u;
                if(Uri.TryCreate(src,UriKind.Absolute,out u)&&!u.IsFile){
                    if(offline)throw new IOException();
                    FetchModel(u,dst,line,i+1<list.Count);
                }else{
                    if(!Path.IsPathRooted(src)){
                        if(src.Split('/','\\').Contains(".."))throw new IOException();
                        src=At(src);
                    }
                    if(src.StartsWith(@"\\")||!File.Exists(src)||new FileInfo(src).Length!=ModelBytes)throw new IOException();
                    if(Path.GetFullPath(src).Equals(Path.GetFullPath(dst),StringComparison.OrdinalIgnoreCase)){
                        if(Digest(dst)!=ModelPin)throw new IOException();
                    }else using(var input=File.OpenRead(src))Stage(input,dst,line,"导入 P75",false);
                }
                selectedP75="";line("配置｜P75 已验证，开始配置依赖");return;
            }catch(System.Net.WebException ex){
                line("配置｜P75 来源 "+(i+1)+" 网络连接失败（"+ex.Status+"）"+(i+1<list.Count?"，切换备用源":""));
            }catch(Exception){
                line("配置｜P75 来源 "+(i+1)+" 不可用或文件校验失败"+(i+1<list.Count?"，切换备用源":""));
            }
        }
        if(selectedP75=="")foreach(var f in new[]{At("ChickenRice-152-Windows-x64-local.zip"),At(@"..\ChickenRice-152-Windows-x64-local.zip")}){
            if(!File.Exists(f))continue;
            using(var zip=System.IO.Compression.ZipFile.OpenRead(f)){
                var entry=zip.GetEntry("models/direct/model.bin");
                if(entry==null||entry.Length!=ModelBytes)continue;
                using(var input=entry.Open())Stage(input,dst,line,"导入 P75",false);
                return;
            }
        }
        throw new IOException("P75 预检未通过，请核对版本和 SHA-256 后重新导入。未下载依赖。");
    }
    static bool HasSource(){
        const string zip="ChickenRice-152-Windows-x64-local.zip";
        if(!File.Exists(At("P75.source"))){
            try{if(PublicSources().Length>0)return true;}catch(IOException){return true;}
        }
        return selectedP75!=""||new[]{@"models\direct\model.bin","P75.bin","model.bin","P75.source",@"..\P75.bin",zip,@"..\"+zip}.Any(f=>File.Exists(At(f)));
    }
    static bool PickPrimary(){
        var dialog=new Microsoft.Win32.OpenFileDialog{Title="选择 P75 合并权重（只读导入，必须通过 SHA-256）",Filter="P75 直译权重|*.bin",CheckFileExists=true};
        if(dialog.ShowDialog(w)!=true)return false;
        selectedP75=dialog.FileName;return true;
    }
    static void FirstRun(){
        if(busy||File.Exists(At(@"runtime\installed.json"))&&File.Exists(At(@"models\direct\model.bin"))&&File.Exists(Work("environment.json")))return;
        if(!HasSource()){
            SetPhase("待导入","请先点击「导入 P75」选择 model.bin，验证通过后才下载依赖。");
            Log("未找到 P75。未下载依赖；请先导入配套模型。");return;
        }
        Begin("setup");
    }
    static int ConfigureConsole(string[] args){
        var a=new List<string>{"--setup"};
        foreach(var flag in args)if(new[]{"--offline","--cpu","--gpu-low","--auto"}.Contains(flag))a.Add(flag);
        using(var s=new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false))){
            s.AutoFlush=true;
            try{
                Prepare(a,s.WriteLine);
                using(var x=new Process{StartInfo=Backend(a)}){
                    x.ErrorDataReceived+=delegate(object o,DataReceivedEventArgs e){if(e.Data!=null)s.WriteLine(e.Data);};
                    x.Start();x.BeginErrorReadLine();string row;
                    while((row=x.StandardOutput.ReadLine())!=null)s.WriteLine(row);
                    x.WaitForExit();return x.ExitCode;
                }
            }catch(Exception e){s.WriteLine(e.Message);return 2;}
        }
    }

    static void Execute(List<string> args,bool pause,Action<int,string> end){
        ThreadPool.QueueUserWorkItem(delegate{
            try{
                if(!pause)Prepare(args,delegate(string message){UI(()=>Line(message,false));});
                var text=new StringBuilder();
                using(var p=new Process{StartInfo=Backend(args)}){
                    p.ErrorDataReceived+=delegate(object sender,DataReceivedEventArgs e){
                        if(e.Data!=null){var t=e.Data;UI(()=>Line(t,!pause));}
                    };
                    p.Start();p.BeginErrorReadLine();
                    string row;
                    while((row=p.StandardOutput.ReadLine())!=null){
                        var s=row;
                        if(text.Length<65536&&!s.Contains(Marker))text.AppendLine(s);
                        if(!String.IsNullOrWhiteSpace(s)&&!s.StartsWith("VAD进度")&&!s.StartsWith("VAD Progress"))
                            UI(()=>Line(s,false));
                    }
                    p.WaitForExit();
                    int rc=p.ExitCode;string value=text.ToString().Trim();UI(()=>end(rc,value));
                }
            }catch(Exception ex){string e=ex.Message;UI(()=>end(-1,e));}
        });
    }
    static void Finish(int rc,string text){
        EndMeter();Poll();bool wasTranslation=translation;
        busy=false;translation=false;pausing=false;canPause=false;T("PauseLabel").Text="暂停";
        if(rc!=0){
            string why=err!=""?err:text;if(!File.Exists(At(@"models\direct\model.bin")))selectedP75="";
            if(why.Length>185)why=why.Substring(0,182)+"…";
            if(!wasTranslation&&why.Contains("未找到 P75"))SetPhase("待导入","请点击「导入 P75」选择配套的 model.bin。也可配置 P75 公共源。");
            else Error((why==""?"运行失败，请打开日志查看":why));
            if(wasTranslation)foreach(var x in tracks)if(x.Status=="翻译中"||x.Status=="待处理")Label(x,"未完成");
        }else if(!wasTranslation){
            SetPhase("就绪",action=="setup"?"配置和模型文件校验已完成，详细结果见日志。":"环境检测通过，详细结果见日志。");
            SetEta(-1);
        }else if(!progressSeen||!(progressStage=="完成"||progressStage=="已跳过"||progressStage=="已暂停")){
            Error("尚未确认最终字幕，请查看日志并继续上次任务。");
        }else if(progressStage=="已暂停"){paused=true;SetEta(-1);}
        else {SetEta(0);paused=false;}
        if(wasTranslation&&showing>0){
            finished=rc==0&&(progressStage=="完成"||progressStage=="已跳过");
            if(finished&&progressStage=="已跳过")active=1;
            ViewTrack(Opt("Follow")?active:showing,finished&&Opt("Follow"));
        }
        if(wasTranslation&&finished&&rc==0)ExportBatch();
        Log("进程已结束，退出码 "+rc+"。");Controls();
    }
    static void RequestPause(){
        if(!busy||!translation||pausing||!canPause)return;
        pausing=true;T("PauseLabel").Text="暂停中";SetPhase("正在暂停","正在等待安全分段边界…");Controls();
        Execute(new List<string>{"--pause"},true,delegate(int code,string s){
            if(!busy)return;
            if(code!=0){pausing=false;Log("暂停未生效，请检查任务阶段。");T("Status").Text="当前阶段无法暂停，请稍候。";Controls();}
        });
    }
    static void Begin(string kind){
        if(busy)return;
        bool resume=kind=="resume",job=resume||kind=="start";
        if(resume){
            string[] f=LastFiles(Read(Work("last.json")));
            if(tracks.Count>0&&!tracks.Select(x=>x.Full).SequenceEqual(f,StringComparer.OrdinalIgnoreCase)){
                if(MessageBox.Show(w,"将载入上次的音轨及其运行模式，替换当前队列。继续吗？","继续上次",MessageBoxButton.YesNo,MessageBoxImage.Question)!=MessageBoxResult.Yes)return;
            }
            if(!Restore(false))return;
        }
        if(kind=="setup"&&!HasSource()){SetPhase("待导入","请先导入 P75，再配置运行环境。");return;}
        if(job&&!HasSource()&&!PickPrimary()){SetPhase("待配置","尚未选择 P75 主译权重。");return;}
        if(job&&Chosen().Length==0){FormatControls();return;}
        if(job&&tracks.Count==0){Pick();if(tracks.Count==0)return;}
        if(!job&&kind=="setup"&&Opt("Offline")){
            Log("仅离线运行已开启，本次修复不会请求网络。");
        }
        var args=new List<string>();int id=Mode();
        if(resume)args.Add("--resume");
        else{
            if(kind=="setup")args.Add("--setup");
            if(kind=="check")args.Add("--check");
            args.Add(flags[id]);
            args.Add("--names");args.Add(Opt("Names")?"on":"off");
            if(id>=3&&threads>0){args.Add("--cpu-threads");args.Add(threads.ToString());}
            if(job&&Opt("Force"))args.Add("--force");
        }
        if(Opt("Offline"))args.Add("--offline");
        if(!resume&&kind!="setup"&&tracks.Count>0){
            args.Add("--");
            args.AddRange(tracks.Select(x=>x.Full));
        }
        lastRaw=Contents(Work("progress.json"));lastJob="";progressStage="";err="";pendingOutput="";
        statusSession=Guid.NewGuid().ToString("N");statusStream=false;
        busy=true;translation=job;progressSeen=false;pausing=false;canPause=false;action=kind;seenTrack=-1;
        if(job){outputDir=exportDir=savedChoice="";paused=false;foreach(var x in tracks)Label(x,"待处理");SetPct(0);T("Done").Text="0 / "+tracks.Count+" 轨";}
        SetEta(-1);SetPhase("准备中",kind=="setup"?"正在配置运行环境并校验模型…":kind=="check"?"正在检测本地设备和文件…":"正在校验模型和输入音轨…");
        Log("—— "+(resume?"继续上次":kind=="setup"?"配置与修复":kind=="check"?"环境检测":"开始翻译")+" · "+tracks.Count+" 轨 ——");
        if(job)StartPages();
        Controls();Execute(args,false,Finish);
    }

    static void SizeView(){
        double width=w.ActualWidth-16, height=w.ActualHeight-39;
        var fit=C<Viewbox>("Fit");
        if(fit.ActualWidth>100)width=fit.ActualWidth;
        if(fit.ActualHeight>100)height=fit.ActualHeight;
        if(width<100||height<100)return;
        double f=Math.Min(1,Math.Min(width/990,height/773));
        root.Width=Math.Min(1550,Math.Floor(width/f));
        root.Height=Math.Min(1120,Math.Floor(height/f));
        UI(()=>SetPct(percent));
    }
    sealed class Theme {
        public string path="",artist="";
        public int alpha=45; public string sky="hole";
        public BitmapSource bitmap;
        public Theme Copy(){return (Theme)MemberwiseClone();}
    }
    static Theme theme=new Theme(),draft;
    static Brush dropBrush;
    static string ThemeFile(){
#if VERIFY
        return At(@"work\149\test-wallpaper.json");
#else
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"ChickenRice\Studio149\wallpaper.json");
#endif
    }
    static string ImageDrop(System.Windows.IDataObject data){
        if(data==null||!data.GetDataPresent(DataFormats.FileDrop))return null;
        var p=data.GetData(DataFormats.FileDrop) as string[];
        return p!=null&&p.Length==1&&Picture(p[0])&&!Directory.Exists(p[0])?p[0]:null;
    }
    static bool Picture(string file){return Regex.IsMatch(file,@"\.(png|jpe?g|bmp)$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);}
    static BitmapSource LoadPicture(string path){
        if(!Picture(path)||!Regex.IsMatch(path,@"^[a-zA-Z]:[\\/]")||new DriveInfo(path.Substring(0,3)).DriveType==DriveType.Network)
            throw new IOException("请选择本机的 PNG、JPG 或 BMP 图片。");
        var info=new FileInfo(path);
        if(!info.Exists)throw new IOException("背景文件已移动或删除，请重新选择。");
        if(info.Length>32*1024*1024)throw new IOException("图片超过 32 MiB，请选择更小的文件。");
        using(var stream=File.OpenRead(info.FullName)){
            var decoder=BitmapDecoder.Create(stream,BitmapCreateOptions.IgnoreColorProfile,BitmapCacheOption.None);
            if(!(decoder is JpegBitmapDecoder||decoder is PngBitmapDecoder||decoder is BmpBitmapDecoder))throw new IOException("图片格式异常。");
            var frame=decoder.Frames[0];
            int width=frame.PixelWidth,height=frame.PixelHeight;
            if(width<1||height<1||(long)width*height>64000000)throw new IOException("请使用 6400 万像素以内的图片。");
            stream.Position=0;
            var img=new BitmapImage();img.BeginInit();
            img.CacheOption=BitmapCacheOption.OnLoad;img.CreateOptions=BitmapCreateOptions.IgnoreColorProfile;
            if(width>=height)img.DecodePixelWidth=Math.Min(width,2560);
            else img.DecodePixelHeight=Math.Min(height,2560);
            img.StreamSource=stream;img.EndInit();img.Freeze();return img;
        }
    }
    // Three cached drawing layers, not a per-star timer or particle controls.
    static bool movingSky=false,skySelected=false;
    static void MakeStars(string id,int width,int height,int seed){
        var place=C<Grid>(id);var random=new Random(seed);
        for(int group=0;group<3;group++){
            var drawing=new DrawingGroup();
            using(var dc=drawing.Open()){
                dc.DrawRectangle(Brushes.Transparent,null,new Rect(0,0,width,height));
                int count=group==0?width*height/1240:width*height/4900;
                for(int j=0;j<count;j++){
                    double x=random.NextDouble()*width,y=random.NextDouble()*height;
                    var pt=new Point(x,y);double r=.32+Math.Pow(random.NextDouble(),3)*(group==0?.78:1.3);
                    var col=j%10==0?Color.FromRgb(255,227,184):j%4==0?Color.FromRgb(141,225,255):Colors.White;
                    var br=new SolidColorBrush(col){Opacity=.36+random.NextDouble()*.62};
                    if(r>1.28 && j%3==0){
                        var glow=new RadialGradientBrush(col,Color.FromArgb(0,col.R,col.G,col.B)){Opacity=.4};
                        dc.DrawEllipse(glow,null,pt,r*6,r*6);
                        var pen=new Pen(br,.85);
                        dc.DrawLine(pen,new Point(x-r*2.8,y),new Point(x+r*2.8,y));
                        dc.DrawLine(pen,new Point(x,y-r*3.4),new Point(x,y+r*3.4));
                    }
                    dc.DrawEllipse(br,null,pt,r,r);
                }
            }
            drawing.Freeze();
            place.Children.Add(new Border{Background=new DrawingBrush(drawing){Stretch=Stretch.Fill},Opacity=group==0?.9:.76,IsHitTestVisible=false});
        }
    }
    static bool orbiting=false;
    static void Orbit(bool active){
        if(active==orbiting)return;
        orbiting=active;
        var layer=C<Canvas>("OrbitDust");
        if(layer.Children.Count==0){
            var r=new Random(161);
            for(int j=0;j<6;j++){
                var dots=new DrawingGroup();
                using(var dc=dots.Open()){
                    dc.DrawRectangle(Brushes.Transparent,null,new Rect(0,0,600,600));
                    for(int k=0;k<85;k++){
                        var a=r.NextDouble()*6.283185;var radius=100+145*r.NextDouble();
                        var p=new Point(300+radius*Math.Cos(a),300+radius*Math.Sin(a));
                        var b=new SolidColorBrush(k%3==0?Color.FromRgb(185,201,255):Color.FromRgb(255,229,200)){Opacity=.3+.7*r.NextDouble()};
                        dc.DrawEllipse(b,null,p,.4+r.NextDouble()*.85,.6+r.NextDouble());
                    }
                }
                dots.Freeze();
                var ring=new Border{Width=600,Height=600,Background=new DrawingBrush(dots),RenderTransform=new RotateTransform(0,300,300)};
                var wrapper=new Canvas{Width=600,Height=600,RenderTransform=new ScaleTransform(1,.091+j*.015,300,300)};
                wrapper.Children.Add(ring);Canvas.SetTop(wrapper,-185);layer.Children.Add(wrapper);
            }
        }
        int i=0;
        foreach(Canvas c in layer.Children){
            var rotate=(RotateTransform)c.Children[0].RenderTransform;
            rotate.BeginAnimation(RotateTransform.AngleProperty,null);
            if(active){
                var anim=new System.Windows.Media.Animation.DoubleAnimation(0,360,TimeSpan.FromSeconds(38+10*i++));
                anim.RepeatBehavior=System.Windows.Media.Animation.RepeatBehavior.Forever;
                System.Windows.Media.Animation.Timeline.SetDesiredFrameRate(anim,15);
                rotate.BeginAnimation(RotateTransform.AngleProperty,anim);
            }
        }
    }
    static void Motion(){
        bool run=skySelected&&w.IsVisible&&w.WindowState!=WindowState.Minimized&&SystemParameters.ClientAreaAnimation&&!SystemParameters.HighContrast;
        Orbit(run&&C<Grid>("EventHorizon").IsVisible);
        if(movingSky==run)return;
        movingSky=run;
        foreach(string key in new[]{"NightStars","HeroStars","OrbitStars"}){
            var layer=C<Grid>(key);
            for(int i=1;i<layer.Children.Count;i++){
                var node=(Border)layer.Children[i];
                node.BeginAnimation(UIElement.OpacityProperty,null);
                if(!run)continue;
                var a=new System.Windows.Media.Animation.DoubleAnimation(i==1?.22:1.0,i==1?1.0:.28,TimeSpan.FromSeconds(i==1?2.9:4.7));
                a.AutoReverse=true;a.RepeatBehavior=System.Windows.Media.Animation.RepeatBehavior.Forever;
                System.Windows.Media.Animation.Timeline.SetDesiredFrameRate(a,12);
                node.BeginAnimation(UIElement.OpacityProperty,a);
            }
        }
    }
    static void StarTheme(bool night,bool animate,bool hole){
        if(night&&C<Grid>("NightStars").Children.Count==0){
            MakeStars("NightStars",1120,826,33);MakeStars("HeroStars",600,295,72);MakeStars("OrbitStars",600,295,91);
        }
        C<Grid>("Night").Visibility=night?Visibility.Visible:Visibility.Collapsed;
        C<Grid>("Lunar").Visibility=night&&!hole?Visibility.Visible:Visibility.Collapsed;
        C<Grid>("EventHorizon").Visibility=night&&hole?Visibility.Visible:Visibility.Collapsed;
        C<System.Windows.Shapes.Rectangle>("Outline").Visibility=night?Visibility.Collapsed:Visibility.Visible;
        T("StudioBrand").Foreground=night?Brushes.White:w.Foreground;
        C<Border>("QuickBar").Background=night?new SolidColorBrush(Color.FromArgb(247,248,249,255)):Brushes.Transparent;
        skySelected=night&&animate;Motion();
    }
    static void ApplyTheme(Theme v){
        bool on=v.bitmap!=null;
        bool night=!on&&v.sky!="plain"&&!SystemParameters.HighContrast;
        StarTheme(night,v.sky=="motion"||v.sky=="hole",v.sky=="hole");
        C<Border>("Wall").Background=on?new ImageBrush(v.bitmap){Stretch=Stretch.UniformToFill,AlignmentX=AlignmentX.Center,AlignmentY=AlignmentY.Center}:null;
        C<Border>("HeaderWash").Visibility=on?Visibility.Visible:Visibility.Collapsed;
        C<Border>("DropZone").Background=(on||night)?Brushes.Transparent:dropBrush;
        C<Viewbox>("DefaultArt").Visibility=(on||night)?Visibility.Collapsed:Visibility.Visible;
        C<Border>("PicturePrompt").Visibility=on?Visibility.Visible:Visibility.Collapsed;
        foreach(var key in new[]{"FilesCard","OptionsCard","FooterCard","LiveCard"}){
            double opacity=1-(on?v.alpha/100.0*(key=="FilesCard"?1:key=="LiveCard"?.62:.45):0);
            var baseColor=night?Color.FromArgb((byte)(key=="LiveCard"?251:245),249,250,255):Color.FromArgb((byte)Math.Round(255*opacity),255,255,255);
            if(on&&key=="FilesCard"){
                var gradient=new LinearGradientBrush{StartPoint=new Point(0,0),EndPoint=new Point(0,1)};
                var shade=Color.FromArgb(236,255,255,255);
                gradient.GradientStops.Add(new GradientStop(shade,0.08));
                gradient.GradientStops.Add(new GradientStop(baseColor,0.24));
                gradient.GradientStops.Add(new GradientStop(baseColor,0.79));
                gradient.GradientStops.Add(new GradientStop(shade,0.96));
                C<Border>(key).Background=gradient;
            }else C<Border>(key).Background=new SolidColorBrush(baseColor);
        }
        T("Credit").Text="插画："+v.artist;T("Credit").ToolTip=T("Credit").Text;
        C<Border>("CreditBox").Visibility=on&&v.artist!=""?Visibility.Visible:Visibility.Collapsed;
    }
    static void BgNote(string error){
        T("BgMessage").Text=error??"PNG、JPG、BMP · 最大 32 MiB · 也可直接拖入";
        T("BgMessage").Foreground=error==null?(Brush)w.FindResource("Muted"):Brushes.Firebrick;
    }
    static void PreviewTheme(){
        if(draft==null)return;
        draft.alpha=(int)C<Slider>("BgAlpha").Value;
        draft.artist=C<TextBox>("BgArtist").Text.Trim();
        T("BgFile").Text=draft.bitmap!=null?Path.GetFileName(draft.path):draft.sky=="plain"?"素色":draft.sky=="still"?"静态星空":draft.sky=="hole"?"星空 Ⅱ · 黑洞":"月夜";
        T("BgValue").Text=draft.alpha+"%";
        C<Slider>("BgAlpha").IsEnabled=C<TextBox>("BgArtist").IsEnabled=draft.bitmap!=null;
        ApplyTheme(draft);
    }
    static void EditTheme(Theme next){
        draft=null;
        C<Slider>("BgAlpha").Value=next.alpha;C<TextBox>("BgArtist").Text=next.artist;
        draft=next;C<Border>("BgPane").Visibility=Visibility.Visible;
        BgNote(null);PreviewTheme();
    }
    static void SelectPicture(string path){
        try{
            var next=new Theme{path=path,bitmap=LoadPicture(path),alpha=draft.alpha,artist=path==draft.path?draft.artist:""};
            EditTheme(next);
        }catch(Exception){BgNote("无法载入，请检查图片是否有效、位于本机且不超过 32 MiB 或 6400 万像素。");}
    }
    static void CloseTheme(){
        draft=null;C<Border>("BgPane").Visibility=Visibility.Collapsed;ApplyTheme(theme);
    }
    static void SaveTheme(){
        if(draft==null)return;
        string file=ThemeFile();
        try{
            if(draft.bitmap==null&&draft.sky=="hole"){if(File.Exists(file))File.Delete(file);}
            else{
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                string temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
                try{
                    File.WriteAllText(temp,new JavaScriptSerializer().Serialize(new {path=draft.path,artist=draft.artist,alpha=draft.alpha,sky=draft.sky}),new UTF8Encoding(false));
                    if(File.Exists(file))File.Replace(temp,file,null);else File.Move(temp,file);
                }finally{if(File.Exists(temp))File.Delete(temp);}
            }
            theme=draft;CloseTheme();
        }catch(Exception){BgNote("背景设置未保存，请检查当前用户的目录权限。");}
    }
    static void SetupTheme(){
        dropBrush=C<Border>("DropZone").Background;
        w.IsVisibleChanged+=delegate{Motion();};w.StateChanged+=delegate{Motion();};
        On("SkyHole",()=>EditTheme(new Theme()));
        On("SkyOn",()=>EditTheme(new Theme{sky="motion"}));
        C<Grid>("EventHorizon").IsVisibleChanged+=delegate{Motion();};
        On("SkyStill",()=>EditTheme(new Theme{sky="still"}));
        On("SkyOff",()=>EditTheme(new Theme{sky="plain"}));
        On("BgSettings",()=>EditTheme(theme.Copy()));On("BgApply",SaveTheme);
        On("BgCancel",CloseTheme);On("BgReset",()=>EditTheme(new Theme()));
        On("BgPick",delegate{
            var d=new Microsoft.Win32.OpenFileDialog{Title="选择本地背景",Filter="背景图片|*.png;*.jpg;*.jpeg;*.bmp",CheckFileExists=true};
            if(d.ShowDialog(w)==true)SelectPicture(d.FileName);
        });
        C<Slider>("BgAlpha").ValueChanged+=delegate{PreviewTheme();};
        C<TextBox>("BgArtist").TextChanged+=delegate{PreviewTheme();};
        if(!File.Exists(ThemeFile())){ApplyTheme(theme);return;}
        try{
            var m=Read(ThemeFile());var path=Get(m,"path");string artist=Get(m,"artist");
            if(String.IsNullOrEmpty(path)){
                string sky=Get(m,"sky","motion");
                theme=new Theme{sky=(sky=="still"||sky=="plain"||sky=="hole")?sky:"motion"};ApplyTheme(theme);return;
            }
            theme=new Theme{path=path,artist=artist.Length<=60?artist:"",alpha=Math.Min(65,Math.Max(5,Num(m,"alpha",45))),bitmap=LoadPicture(path)};
            ApplyTheme(theme);
        }catch(Exception){theme=new Theme();ApplyTheme(theme);Log("自定义背景不可用，已显示默认背景。");}
    }
    static bool Components(params string[] prefixes){
        try{
            var map=Read(At("models146.json"));if(map==null)return false;
            int count=0;
            foreach(var pair in map){
                if(!prefixes.Any(prefix=>pair.Key.StartsWith(prefix,StringComparison.Ordinal)))continue;
                var file=new FileInfo(At(pair.Key));
                long bytes;
                if(!file.Exists||!Int64.TryParse(Get(pair.Value as Map,"bytes"),out bytes)||file.Length!=bytes)return false;
                count++;
            }
            return count>0;
        }catch{return false;}
    }
    static void Mount(){
        using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("Studio.xaml")){
            w=(Window)XamlReader.Load(stream);
        }
        root=C<Grid>("CanvasRoot");queue=C<ListBox>("Queue");queue.ItemsSource=tracks;
        w.Width=Math.Min(w.Width,SystemParameters.WorkArea.Width);w.Height=Math.Min(w.Height,SystemParameters.WorkArea.Height);
        w.SourceInitialized+=delegate{SizeView();};
        w.SizeChanged+=delegate{SizeView();};
        w.Loaded+=delegate{SizeView();};
        w.Closing+=delegate(object sender,CancelEventArgs e){
            if(busy){e.Cancel=true;T("Status").Text="任务仍在运行，请先暂停或等待结束。";Log("为保留进度，操作结束前不能退出。");}
        };
        w.PreviewKeyDown+=delegate(object sender,System.Windows.Input.KeyEventArgs e){
            if(e.Key==System.Windows.Input.Key.Escape){if(draft!=null)CloseTheme();else ShowLog(false);e.Handled=true;}
            if(draft==null&&e.Key==System.Windows.Input.Key.O && System.Windows.Input.Keyboard.Modifiers==System.Windows.Input.ModifierKeys.Control && !busy){Pick();e.Handled=true;}
        };
        root.PreviewDragOver+=delegate(object sender,DragEventArgs e){
            bool ok=C<Border>("Shade").Visibility!=Visibility.Visible&&e.Data.GetDataPresent(DataFormats.FileDrop)&&(ImageDrop(e.Data)!=null||(!busy&&draft==null));
            e.Effects=ok?DragDropEffects.Copy:DragDropEffects.None;e.Handled=true;
            C<Border>("DragCover").Visibility=ok&&ImageDrop(e.Data)==null?Visibility.Visible:Visibility.Collapsed;
        };
        root.DragLeave+=delegate{C<Border>("DragCover").Visibility=Visibility.Collapsed;};
        root.PreviewDrop+=delegate(object sender,DragEventArgs e){
            C<Border>("DragCover").Visibility=Visibility.Collapsed;
            if(C<Border>("Shade").Visibility!=Visibility.Visible)AcceptDrop(e.Data);e.Handled=true;
        };
        C<Border>("DropZone").MouseLeftButtonUp+=delegate{Pick();};
        queue.AddHandler(ButtonBase.ClickEvent,new RoutedEventHandler(delegate(object sender,RoutedEventArgs e){
            var b=e.OriginalSource as Button;
            if(b!=null&&!busy){var tr=b.DataContext as Track;if(tr!=null){tracks.Remove(tr);Reset();}}
        }));
        lines=C<ListBox>("Lines");
        On("LivePrev",()=>Step(-1));On("LiveNext",()=>Step(1));
        On("ToQueue",()=>Panel(false));On("ShowLive",delegate{Panel(true);ViewTrack(showing,Opt("Follow"));});
        C<CheckBox>("Follow").Checked+=delegate{ViewTrack(active,true);};
        On("AddFile",Pick);On("AddFolder",Folder);On("Clear",delegate{tracks.Clear();Reset();});
        On("ImportPrimary",delegate{if(!busy&&PickPrimary())Begin("setup");});
        On("Speed",SpeedTest);On("Check",()=>Begin("check"));On("Setup",()=>Begin("setup"));On("Start",()=>Begin("start"));On("Resume",()=>Begin("resume"));On("Pause",RequestPause);
        On("Export",ExportBatch);
        foreach(string fmt in formats){
            var box=C<CheckBox>("Fmt"+fmt);box.Checked+=FormatChanged;box.Unchecked+=FormatChanged;
        }
        On("Output",OpenOutput);On("Log",()=>ShowLog(true));On("CloseLog",()=>ShowLog(false));
        On("Copy",delegate{try{Clipboard.SetText(C<TextBox>("LogBox").Text);}catch(Exception e){Log(e.Message);}});
        foreach(string name in devices)C<RadioButton>(name).Checked+=delegate{RefreshModes();T("ModeBadge").Text="日语  →  中文";};
        On("Minus",delegate{threads=Math.Max(1,(threads==0?cap:threads)-1);RefreshModes();});
        On("Plus",delegate{threads=Math.Min(cap,threads+1);RefreshModes();});
        timer=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(300)};
        timer.Tick+=delegate{Poll();TickEta();};timer.Start();
        SetupTheme();
        C<CheckBox>("Names").IsChecked=Components("models/ja/","models/uie/");
        Log("Faster-Whisper-ASMR-Studio v0.1.0-rc.2 · 轻量版。第一次运行按设备下载安装依赖，模型只接受 P75。");
        Log("自动模式将按设备选择 CPU 或 GPU 运行库。仅离线运行不访问下载源。");
        Reset();
    }
    static void Initial(string[] args){
        if(args.Length>0){Add(args);return;}
        Map p=RecentStatus();string s=Get(p,"stage");
        if(s=="完成"||s=="已跳过"){outputDir=Get(p,"output");FormatControls();return;}
        if(p!=null&&s!=""&&Restore(true)){
            Paint(p,true);Log("发现未完成的批次。可点击继续上次，使用此前的音轨和设置。");
        }
    }
    [STAThread]
    static int Main(string[] args){
        bool info=args.Contains("--ui-info");
        try{
            var app=new Application();
            app.DispatcherUnhandledException+=delegate(object sender,DispatcherUnhandledExceptionEventArgs e){
                if(w!=null)Error(e.Exception.Message);e.Handled=true;
            };
            Mount();
            if(args.Contains("--network-test")){
                if(args.Contains("--offline"))return 0;
                using(var wr=new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false))){wr.AutoFlush=true;return NetworkTest(wr.WriteLine);}
            }
            if(args.Contains("--bootstrap"))return ConfigureConsole(args);
            if(info){
                var values=args.Where(x=>x!="--ui-info"&&x!="--json").ToArray();
                var drop=new DataObject(DataFormats.FileDrop,values);
                AcceptDrop(drop);
                string json=new JavaScriptSerializer().Serialize(new {kind="WPF153",progressStream=true,publicP75=true,gate=true,sky=theme.sky,title=w.Title,brand=T("StudioBrand").Text,product=FileVersionInfo.GetVersionInfo(Assembly.GetExecutingAssembly().Location).ProductName,bootstrap=true,names=Opt("Names"),primary="P75_135",enhanced=true,localBackground=true,selected=Chosen(),available=formats,backend=File.Exists(At(@"app\launch147.py")),queue=tracks.Count,modes=devices.Length,defaultMode=modes[Mode()]});
                byte[] buf=Encoding.UTF8.GetBytes(json+"\n");
                using(Stream s=Console.OpenStandardOutput()){s.Write(buf,0,buf.Length);s.Flush();}
                return 0;
            }
#if VERIFY
            return Verify(app,args);
#else
            bool offline=args.Contains("--offline");
            if(offline)C<CheckBox>("Offline").IsChecked=true;
            Initial(args.Where(v=>v!="--offline").ToArray());
            w.ContentRendered+=delegate{FirstRun();};return app.Run(w);
#endif
        }catch(Exception ex){
            if(info){Console.Error.WriteLine(ex.ToString());return 2;}
#if VERIFY
            Console.Error.WriteLine(ex.ToString());return 3;
#else
            MessageBox.Show("无法启动："+ex.Message,"Faster-Whisper-ASMR-Studio",MessageBoxButton.OK,MessageBoxImage.Error);return 2;
#endif
        }
    }

#if VERIFY
    static bool sawPreview;
    static string outdir;
    static void Snap(string name){
        w.UpdateLayout();root.UpdateLayout();
        var bmp=new RenderTargetBitmap((int)root.ActualWidth,(int)root.ActualHeight,96,96,PixelFormats.Pbgra32);
        bmp.Render(root);var e=new PngBitmapEncoder();e.Frames.Add(BitmapFrame.Create(bmp));
        using(var f=File.Create(Path.Combine(outdir,name+".png")))e.Save(f);
    }
    static void Press(string name){
        if(!B(name).IsEnabled)throw new Exception("disabled "+name);
        B(name).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
    }
    static void Need(bool ok,string s){if(!ok)throw new Exception(s);}
    static void ThemeTest(string mode){
        string file=Path.Combine(outdir,"本机 & 背景 [149] 100%.png");
        if(mode=="wall"){
            Need(theme.bitmap==null,"start default");
            var vis=new DrawingVisual();
            using(var d=vis.RenderOpen()){
                var sky=new LinearGradientBrush(Color.FromRgb(91,107,196),Color.FromRgb(251,191,178),90);
                d.DrawRectangle(sky,null,new Rect(0,0,1200,900));
                d.DrawEllipse(Brushes.LemonChiffon,null,new Point(411,290),89,89);
                var colors=new[]{"#9F97D5","#7D77BC","#525B9F","#343770"};
                var paths=new[]{"M0 385L98 325 170 364 300 275 415 381 550 320 730 400 995 280 1200 401 V900H0Z","M0 280L170 415 260 380 415 490 720 310 960 440 1200 260 V900H0Z","M0 380 L300 550 500 500 800 548 1200 410 V900H0Z","M0 590 L450 650 1200 527 V900H0Z"};
                for(int i=0;i<paths.Length;i++)d.DrawGeometry((Brush)new BrushConverter().ConvertFromString(colors[i]),null,Geometry.Parse(paths[i]));
            }
            var test=new RenderTargetBitmap(1200,900,96,96,PixelFormats.Pbgra32);test.Render(vis);
            foreach(var enc in new BitmapEncoder[]{new BmpBitmapEncoder(),new JpegBitmapEncoder(),new PngBitmapEncoder()}){
                string path=Path.ChangeExtension(file,enc is PngBitmapEncoder?"png":enc is JpegBitmapEncoder?"jpg":"bmp");
                enc.Frames.Add(BitmapFrame.Create(test));using(var f=File.Create(path))enc.Save(f);
                Need(LoadPicture(path).PixelWidth==1200,"decoder");
            }
            var drop=new DataObject(DataFormats.FileDrop,new string[]{file});
            Need(ImageDrop(drop)==file,"image drop");
            AcceptDrop(drop);Need(draft!=null&&draft.bitmap!=null&&tracks.Count==0,"preview");
            C<Slider>("BgAlpha").Value=58;C<TextBox>("BgArtist").Text="测试图 · 本地预览";
            Snap("settings");Press("BgCancel");Need(theme.bitmap==null&&!File.Exists(ThemeFile()),"cancel");
            Press("BgSettings");SelectPicture(file);C<Slider>("BgAlpha").Value=58;C<TextBox>("BgArtist").Text="测试图 · 本地预览";
            Press("BgApply");Need(theme.alpha==58&&File.Exists(ThemeFile()),"save");
            Snap("background");Press("BgSettings");SelectPicture(file+"-bad.jpg");
            Need(draft.bitmap!=null,"preserve on invalid");Press("BgCancel");
            Console.WriteLine("PASS PNG, JPG, BMP, drop, preview, cancel, local save, invalid input");
        }else if(mode=="restart"){
            Need(theme.bitmap!=null&&theme.alpha==58&&theme.artist=="测试图 · 本地预览","reopen");
            Press("BgSettings");Press("BgReset");Press("BgCancel");Need(theme.bitmap!=null,"reset cancel");
            Press("BgSettings");C<Slider>("BgAlpha").Value=55;Press("BgApply");Need(Num(Read(ThemeFile()),"alpha")==55,"overwrite config");
            File.Move(file,file+".moved");Console.WriteLine("PASS restart, credit, slider, resave, source unlocked");
        }else{
            Need(theme.bitmap==null&&File.Exists(ThemeFile()),"missing fallback");
            Press("BgSettings");Press("BgReset");Press("BgApply");Need(!File.Exists(ThemeFile()),"reset");
            File.Move(file+".moved",file);
            Console.WriteLine("PASS missing file fallback, reset to default");
        }
    }
    static int Verify(Application app,string[] args){
        outdir=args[0];bool live=args[1]=="live";
        w.WindowStartupLocation=WindowStartupLocation.Manual;w.ShowInTaskbar=false;w.ShowActivated=false;w.Left=-30000;w.Top=-30000;w.Width=1120;w.Height=866;
        w.Show();w.UpdateLayout();SizeView();
        if(args[1]=="wall"||args[1]=="restart"||args[1]=="missing"){ThemeTest(args[1]);return 0;}
        Snap("empty");
        AcceptDrop(new DataObject(DataFormats.FileDrop,new string[]{args[2],args[3],args[2]}));
        Need(tracks.Count==2,"drag failed");Snap("queue");
        Press("Clear");Need(tracks.Count==0,"clear failed");
        AcceptDrop(new DataObject(DataFormats.FileDrop,new string[]{Path.GetDirectoryName(args[2])}));
        Need(tracks.Count==2&&tracks[0].Full==args[2]&&tracks[1].Full==args[3],"folder sort or literal paths failed");
        foreach(var name in devices){C<RadioButton>(name).IsChecked=true;Need(modes[Mode()]==C<RadioButton>(name).Tag.ToString(),"mode");}
        Press("Minus");Need(threads==cap-1,"cpu threads");Press("Plus");Need(threads==cap,"cpu increment");
        C<RadioButton>("Auto").IsChecked=true;
        Press("Log");Need(C<Border>("Shade").Visibility==Visibility.Visible,"log");Press("CloseLog");
        Console.WriteLine("PASS drop file/folder, dedup, five modes, threads, log");
        if(args[1]=="formats"){
            Need(Chosen().SequenceEqual(new[]{"LRC"}),"default");
            C<CheckBox>("FmtLRC").IsChecked=false;
            Need(!B("Start").IsEnabled&&!B("Export").IsEnabled&&!B("Resume").IsEnabled,"empty set");
            C<CheckBox>("FmtLRC").IsChecked=true;
            busy=true;translation=true;progressSeen=true;progressStage="完成";
            lastRaw=Contents(Work("progress.json"));outputDir=args[4];
            SetPhase("完成","测试");SetPct(100);StartPages();Controls();
            Need(!C<StackPanel>("Formats").IsEnabled,"lock");
            Finish(0,"");
            Need(savedChoice=="LRC"&&Directory.GetFiles(exportDir,"*",SearchOption.AllDirectories).Length==2,"default export: "+T("Status").Text);
            string defaultDir=exportDir;
            Press("Export");Need(exportDir==defaultDir,"same batch reuse");
            for(int mask=1;mask<32;mask++){
                for(int j=0;j<5;j++)C<CheckBox>("Fmt"+formats[j]).IsChecked=(mask&(1<<j))!=0;
                Press("Export");var picked=Chosen();
                Need(savedChoice==String.Join("+",picked),"selection: "+T("Status").Text);
                string[] files=Directory.GetFiles(exportDir,"*",SearchOption.AllDirectories);
                Need(files.Length==picked.Length*2&&picked.All(x=>files.Count(f=>Path.GetExtension(f)=="."+x.ToLowerInvariant())==2),"unexpected files");
            }
            Snap("formats");
            Console.WriteLine("PASS LRC only x2; 31 choices x2 tracks; locks, reuse, final text and re-export");
            return 0;
        }
        if(!live){
            w.Width=860;w.Height=600;w.UpdateLayout();SizeView();Snap("compact");
            return 0;
        }
        C<CheckBox>("Offline").IsChecked=true;
        var start=DateTime.UtcNow;var wait=new DispatcherTimer{Interval=TimeSpan.FromMilliseconds(110)};
        int n=0;bool eta=false,shot=false,pausedOnce=false;
        Action<string> write=delegate(string s){Console.WriteLine(s);File.AppendAllText(Path.Combine(outdir,"ui-check.log"),s+"\r\n");};
        wait.Tick+=delegate{
            try{
                if(DateTime.UtcNow-start>TimeSpan.FromMinutes(6))throw new Exception("GUI verification timeout");
                if(busy&&progressSeen&&etaSeconds>0&&percent>0&&percent<95){eta=true;if(!shot){Snap("progress");shot=true;}}
                if(n==1&&busy&&canPause&&!pausing&&Num(Read(Work("progress.json")),"completed")==1){
                    Press("Pause");write("PAUSE clicked "+phase+" "+percent);n=2;return;
                }
                if(busy)return;
                File.WriteAllText(Path.Combine(outdir,"ui-runtime.log"),C<TextBox>("LogBox").Text);
                if(phase=="异常")throw new Exception(T("Status").Text);
                if(n==0){write("START");Press("Start");n=1;}
                else if(n==1)throw new Exception("did not observe pause window");
                else if(n==2){
                    Need(paused&&B("Resume").IsEnabled,"pause failed: "+phase);
                    Snap("paused");pausedOnce=true;write("RESUME clicked "+phase);Press("Resume");n=3;
                }else if(n==3){
                    Need(phase=="完成"&&percent==100&&Directory.Exists(outputDir),"completion failed: "+phase);
                    Need(Directory.GetFiles(outputDir,"*.srt",SearchOption.AllDirectories).Length==2&&Directory.GetFiles(outputDir,"*.lrc",SearchOption.AllDirectories).Length==2,"subtitles");
                    Need(sawPreview&&Page(2).final&&lines.Items.Count>0,"missing preview/final cues");
                    Press("LivePrev");Need(Page(1).final&&showing==1&&lines.Items.Count>0,"prev");
                    Press("LiveNext");Need(showing==2,"next");
                    Press("ToQueue");Need(B("ShowLive").IsVisible,"missing queue switch");Press("ShowLive");
                    Need(savedChoice=="LRC"&&Directory.GetFiles(exportDir,"*",SearchOption.AllDirectories).All(f=>f.EndsWith(".lrc")),"default live LRC");
                    write("PASS LRC only; live cues, final SRT, previous/next, queue toggle");
                    write("FINISHED "+outputDir);Snap("finished");Press("Start");n=4;
                }else if(n==4){
                    Need(savedChoice=="LRC"&&Page(1).final&&lines.Items.Count>0&&phase=="已跳过"&&eta&&pausedOnce,"skip, eta or pause");
                    write("PASS verified 100%, ETA, pause, resume, skip");wait.Stop();app.Shutdown(0);
                }
            }catch(Exception ex){write("ERROR "+ex);wait.Stop();app.Shutdown(4);}
        };wait.Start();return app.Run();
    }
#endif
}
