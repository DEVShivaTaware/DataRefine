// Build from the project root with scripts/build_launcher.ps1.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class DataRefine
{
    [STAThread]
    private static int Main()
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, @".venv\Scripts\pythonw.exe");
        if (!File.Exists(python) || !File.Exists(Path.Combine(root, @"src\datarefine\__main__.py")))
            return Fail("Keep DataRefine.exe in the project folder with src and .venv. Use a shortcut to launch it from another folder.");

        try
        {
            var start = new ProcessStartInfo(python, "-I -m datarefine gui")
            {
                WorkingDirectory = root,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            using (Process app = Process.Start(start))
            {
                if (app != null)
                {
                    app.WaitForExit();
                    if (app.ExitCode == 0)
                        return 0;
                }
            }
        }
        catch (System.ComponentModel.Win32Exception)
        {
            return Fail("Windows could not start the project's Python environment.");
        }
        return Fail("DataRefine closed unexpectedly. Check the project virtual environment and GUI dependencies.");
    }

    private static int Fail(string message)
    {
        MessageBox.Show(message, "DataRefine", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }
}

