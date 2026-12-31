// The desktop app's starter. It has no window of its own: it sets the app up when needed, starts it hidden, and ends.
// Build it with build.ps1.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

[assembly: AssemblyTitle("Model Forge")]
[assembly: AssemblyProduct("Model Forge")]
[assembly: AssemblyVersion("1.0.0.0")]

internal static class ModelForge
{
    private const string Title = "Model Forge";
    private const string EnoughPython = "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 3)";
    private const int AnyProcess = -1;

    /// <summary>Lets another program bring a window to the front in this one's place.</summary>
    [DllImport("user32.dll")]
    private static extern bool AllowSetForegroundWindow(int processId);

    /// <summary>Sets the app up when needed and starts it. Returns 0 when it was started.</summary>
    [STAThread]
    private static int Main()
    {
        string project = AppDomain.CurrentDomain.BaseDirectory;
        try
        {
            if (!File.Exists(Path.Combine(project, "run.py")))
            {
                return Fail("Model Forge.exe must stay in the Model Forge folder, beside run.py.\n\nTo start it from elsewhere, use a shortcut to it.");
            }
            if (!IsSetUp(project) && !SetUp(project))
            {
                return 1;
            }
            AllowSetForegroundWindow(AnyProcess);
            Start(project, Path.Combine(project, @".venv\Scripts\pythonw.exe"), "run.py --app", true);
            return 0;
        }
        catch (Exception error)
        {
            return Fail("Model Forge could not be started.\n\n" + error.Message);
        }
    }

    /// <summary>Whether the app's own Python and its packages are there.</summary>
    private static bool IsSetUp(string project)
    {
        return File.Exists(Path.Combine(project, @".venv\Scripts\pythonw.exe"))
            && Directory.Exists(Path.Combine(project, @".venv\Lib\site-packages\uvicorn"))
            && Directory.Exists(Path.Combine(project, @".venv\Lib\site-packages\numpy"));
    }

    /// <summary>Runs the setup in a console the user can see, and says when it did not work.</summary>
    private static bool SetUp(string project)
    {
        string python = FindPython(project);
        if (python == null)
        {
            Fail("Model Forge needs Python 3.11 or newer, and it is not installed on this PC.\n\nInstall it from python.org, then start Model Forge again.");
            return false;
        }
        // The console stays open after a failure, so that its last lines can be read.
        string command = "/c title Setting up Model Forge & " + python + " run.py --setup || (pause & exit /b 1)";
        using (Process setup = Start(project, "cmd.exe", command, false))
        {
            setup.WaitForExit();
            if (setup.ExitCode == 0 && IsSetUp(project))
            {
                return true;
            }
        }
        Fail("Setting up Model Forge did not work, so it was not started.\n\nThe setup needs the internet, to fetch a few packages. Start Model Forge again to retry.");
        return false;
    }

    /// <summary>The command of a new enough Python, or null.</summary>
    private static string FindPython(string project)
    {
        foreach (string python in new[] { "py -3", "python" })
        {
            string[] words = python.Split(' ');
            string options = words.Length > 1 ? words[1] + " " : "";
            try
            {
                using (Process test = Start(project, words[0], options + "-c \"" + EnoughPython + "\"", true))
                {
                    test.WaitForExit();
                    if (test.ExitCode == 0)
                    {
                        return python;
                    }
                }
            }
            catch (System.ComponentModel.Win32Exception)
            {
                // There is no such program.
            }
        }
        return null;
    }

    /// <summary>Starts a program in the project's folder, with or without a console of its own.</summary>
    private static Process Start(string project, string program, string arguments, bool hidden)
    {
        ProcessStartInfo start = new ProcessStartInfo(program, arguments);
        start.WorkingDirectory = project;
        start.UseShellExecute = false;
        start.CreateNoWindow = hidden;
        return Process.Start(start);
    }

    /// <summary>Shows a message and returns the exit code of a failed start.</summary>
    private static int Fail(string message)
    {
        MessageBox.Show(message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }
}
