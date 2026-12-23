// Fake "py.exe" used ONLY by tests/cmd_launcher_test.py.
//
// Why a real .exe and not a .cmd:
//   Real py.exe is a native executable. A batch-file stand-in behaves
//   differently: in cmd.exe, "batch calls batch" has its own nesting
//   semantics, so a .cmd stub either fails to return control or kills the
//   caller. Neither matches real py.exe, so a .cmd stub would test a
//   situation that never happens in the field.
//
//   This file is compiled at test time by csc.exe (.NET Framework) into a
//   temporary py.exe. It is a test fixture only: it is never shipped in the
//   distribution package (tests/ is excluded by .packageignore) and it is
//   not part of the app itself.
//
// Behaviour (mirrors py.exe closely enough for the launcher probe):
//   py -3 -c "code"      -> drop the version selector, run python -c "code"
//   py -3 script.py args -> drop the version selector, run python script.py args
//
// Environment:
//   EXPVIZ_TEST_PYTHON  : full path to the real python.exe to forward to
//   EXPVIZ_TEST_PY_LOG  : optional path; each invocation appends its
//                         argument vector so the test can assert exactly
//                         what 启动.cmd asked py.exe to do.
//
// Source is kept pure ASCII on purpose: csc.exe without a BOM decodes
// source using the console ANSI code page.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;

internal static class FakePy
{
    // Quote one argument following the CommandLineToArgvW rules used by
    // the CRT / CreateProcess consumers on Windows.
    private static string Quote(string s)
    {
        if (s.Length == 0)
        {
            return "\"\"";
        }

        bool needQuote = false;
        for (int i = 0; i < s.Length; i++)
        {
            char c = s[i];
            if (c == ' ' || c == '\t' || c == '"' || c == '\n' || c == '\v')
            {
                needQuote = true;
                break;
            }
        }
        if (!needQuote)
        {
            return s;
        }

        StringBuilder sb = new StringBuilder();
        sb.Append('"');
        int backslashes = 0;
        for (int i = 0; i < s.Length; i++)
        {
            char c = s[i];
            if (c == '\\')
            {
                backslashes++;
                continue;
            }
            if (c == '"')
            {
                sb.Append('\\', backslashes * 2 + 1);
                sb.Append('"');
                backslashes = 0;
                continue;
            }
            sb.Append('\\', backslashes);
            backslashes = 0;
            sb.Append(c);
        }
        sb.Append('\\', backslashes * 2);
        sb.Append('"');
        return sb.ToString();
    }

    private static bool IsVersionSelector(string s)
    {
        // "-3", "-3.11", "-3.13", ... but not "-c" and not "-m"
        if (s.Length < 2 || s[0] != '-')
        {
            return false;
        }
        if (s[1] < '0' || s[1] > '9')
        {
            return false;
        }
        for (int i = 1; i < s.Length; i++)
        {
            char c = s[i];
            if ((c < '0' || c > '9') && c != '.')
            {
                return false;
            }
        }
        return true;
    }

    public static int Main(string[] rawArgs)
    {
        List<string> args = new List<string>();
        for (int i = 0; i < rawArgs.Length; i++)
        {
            if (i == 0 && IsVersionSelector(rawArgs[i]))
            {
                continue;
            }
            args.Add(rawArgs[i]);
        }

        string log = Environment.GetEnvironmentVariable("EXPVIZ_TEST_PY_LOG");
        if (!string.IsNullOrEmpty(log))
        {
            try
            {
                StringBuilder block = new StringBuilder();
                for (int i = 0; i < args.Count; i++)
                {
                    block.Append(args[i]);
                    block.Append('\n');
                }
                block.Append("---INVOCATION---\n");
                File.AppendAllText(log, block.ToString(), new UTF8Encoding(false));
            }
            catch (Exception)
            {
                // logging must never break the launcher path
            }
        }

        string python = Environment.GetEnvironmentVariable("EXPVIZ_TEST_PYTHON");
        if (string.IsNullOrEmpty(python))
        {
            python = "python";
        }

        ProcessStartInfo psi = new ProcessStartInfo();
        psi.FileName = python;
        psi.UseShellExecute = false;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;

        StringBuilder cmd = new StringBuilder();
        for (int i = 0; i < args.Count; i++)
        {
            if (i > 0)
            {
                cmd.Append(' ');
            }
            cmd.Append(Quote(args[i]));
        }
        psi.Arguments = cmd.ToString();

        try
        {
            using (Process child = Process.Start(psi))
            {
                string stdout = child.StandardOutput.ReadToEnd();
                string stderr = child.StandardError.ReadToEnd();
                Console.Out.Write(stdout);
                Console.Error.Write(stderr);
                child.WaitForExit();
                return child.ExitCode;
            }
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("FakePy could not start python: " + ex.Message);
            return 9009;
        }
    }
}
