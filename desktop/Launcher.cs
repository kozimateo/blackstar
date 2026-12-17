using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
class Launcher {
 [STAThread] static int Main(string[] args){
  try{
   string root=AppDomain.CurrentDomain.BaseDirectory;
   var info=new ProcessStartInfo(Path.Combine(root,"runtime","python.exe"),
      "-I -B -X utf8 desktop\\start.py"+(args.Length==1&&args[0]=="--test"?" --test":""));
   info.WorkingDirectory=root;info.UseShellExecute=false;info.CreateNoWindow=true;
   info.RedirectStandardError=true;
   using(var p=Process.Start(info)){
    string log=p.StandardError.ReadToEnd();p.WaitForExit();
    if(p.ExitCode!=0)throw new Exception(log.Substring(Math.Max(0,log.Length-900)));
   }
   return 0;
  }catch(Exception e){
   if(args.Length==0)MessageBox.Show(e.Message,"Black Star");
   else Console.Error.WriteLine(e.Message);
   return 1;
  }
 }
}