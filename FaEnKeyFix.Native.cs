using System;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal static class NativeBridge
{
    private const uint INPUT_KEYBOARD = 1;
    private const uint KEYEVENTF_EXTENDEDKEY = 0x0001;
    private const uint KEYEVENTF_KEYUP = 0x0002;
    private const ushort VK_SHIFT = 0x10;
    private const ushort VK_CONTROL = 0x11;
    private const ushort VK_HOME = 0x24;
    private const ushort VK_C = 0x43;
    private const ushort VK_V = 0x56;

    [StructLayout(LayoutKind.Sequential)]
    private struct KEYBDINPUT
    {
        public ushort wVk;
        public ushort wScan;
        public uint dwFlags;
        public uint time;
        public UIntPtr dwExtraInfo;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct MOUSEINPUT
    {
        public int dx;
        public int dy;
        public uint mouseData;
        public uint dwFlags;
        public uint time;
        public UIntPtr dwExtraInfo;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct HARDWAREINPUT
    {
        public uint uMsg;
        public ushort wParamL;
        public ushort wParamH;
    }

    [StructLayout(LayoutKind.Explicit)]
    private struct INPUTUNION
    {
        [FieldOffset(0)] public MOUSEINPUT mi;
        [FieldOffset(0)] public KEYBDINPUT ki;
        [FieldOffset(0)] public HARDWAREINPUT hi;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct INPUT
    {
        public uint type;
        public INPUTUNION U;
    }

    [DllImport("user32.dll", SetLastError = true)]
    private static extern uint SendInput(uint nInputs, INPUT[] pInputs, int cbSize);

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool SetForegroundWindow(IntPtr hWnd);

    [DllImport("user32.dll")]
    private static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);

    private const uint KEYEVENTF_KEYUP_LEGACY = 0x0002;

    private static INPUT Key(ushort vk, bool keyUp, bool extended)
    {
        INPUT item = new INPUT();
        item.type = INPUT_KEYBOARD;
        item.U.ki.wVk = vk;
        item.U.ki.wScan = 0;
        item.U.ki.dwFlags = (keyUp ? KEYEVENTF_KEYUP : 0) |
                           (extended ? KEYEVENTF_EXTENDEDKEY : 0);
        item.U.ki.time = 0;
        item.U.ki.dwExtraInfo = UIntPtr.Zero;
        return item;
    }

    private static void SendEvents(params INPUT[] inputs)
    {
        uint sent = SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(INPUT)));
        if (sent != inputs.Length)
            throw new InvalidOperationException(
                "SendInput sent " + sent + "/" + inputs.Length +
                "; WinError=" + Marshal.GetLastWin32Error() +
                "; INPUT-size=" + Marshal.SizeOf(typeof(INPUT)));
    }

    private static void SelectToLineStart()
    {
        // Home is an extended navigation key. Keep Shift held for the full Home press.
        SendEvents(
            Key(VK_SHIFT, false, false),
            Key(VK_HOME, false, true),
            Key(VK_HOME, true, true),
            Key(VK_SHIFT, true, false));
    }

    private static void SendChord(ushort key)
    {
        SendEvents(
            Key(VK_CONTROL, false, false), Key(key, false, false),
            Key(key, true, false), Key(VK_CONTROL, true, false));
    }

    // Diagnostic alternative for Ctrl+C: legacy keybd_event API.
    private static void SendCopyChordLegacy()
    {
        keybd_event((byte)VK_CONTROL, 0, 0, UIntPtr.Zero);
        Thread.Sleep(35);
        keybd_event((byte)VK_C, 0, 0, UIntPtr.Zero);
        Thread.Sleep(35);
        keybd_event((byte)VK_C, 0, KEYEVENTF_KEYUP_LEGACY, UIntPtr.Zero);
        Thread.Sleep(35);
        keybd_event((byte)VK_CONTROL, 0, KEYEVENTF_KEYUP_LEGACY, UIntPtr.Zero);
    }

    private static string Encode(string value)
    {
        return Convert.ToBase64String(Encoding.UTF8.GetBytes(value ?? String.Empty));
    }

    private static void WriteError(string message)
    {
        Console.WriteLine("ERR:" + Encode(message));
    }

    private static bool SetClipboardText(string value)
    {
        for (int i = 0; i < 10; i++)
        {
            try
            {
                Clipboard.SetText(value, TextDataFormat.UnicodeText);
                return true;
            }
            catch (ExternalException) { Thread.Sleep(50); }
            catch (ThreadStateException) { Thread.Sleep(50); }
        }
        return false;
    }

    private static int Capture(int timeoutMs, int pauseMs)
    {
        IntPtr targetWindow = GetForegroundWindow();
        Console.Error.WriteLine("CAPTURE-TARGET hwnd=0x" + targetWindow.ToInt64().ToString("X"));
        try
        {
            SelectToLineStart();
        }
        catch (Exception ex)
        {
            WriteError("Selection keystrokes failed: " + ex.Message);
            return 11;
        }

        Console.Error.WriteLine("SELECTION_SENT; inspect the target window during the pause.");
        if (pauseMs > 0) Thread.Sleep(pauseMs);

        string marker = "__FAEN_NATIVE_CAPTURE_" + Guid.NewGuid().ToString("N") + "__";
        if (!SetClipboardText(marker))
        {
            WriteError(".NET could not write the clipboard marker.");
            return 3;
        }

        IntPtr beforeCopyWindow = GetForegroundWindow();
        Console.Error.WriteLine("BEFORE-COPY hwnd=0x" + beforeCopyWindow.ToInt64().ToString("X") +
            "; target=0x" + targetWindow.ToInt64().ToString("X"));
        if (beforeCopyWindow != targetWindow && targetWindow != IntPtr.Zero)
        {
            bool restored = SetForegroundWindow(targetWindow);
            Thread.Sleep(120);
            Console.Error.WriteLine("FOCUS-RESTORE attempted=true; result=" + restored +
                "; now=0x" + GetForegroundWindow().ToInt64().ToString("X"));
        }
        try
        {
            SendCopyChordLegacy();
            Console.Error.WriteLine("CTRL-C-LEGACY sent=true");
        }
        catch (Exception ex) { WriteError("Legacy Ctrl+C failed: " + ex.Message); return 4; }

        DateTime deadline = DateTime.UtcNow.AddMilliseconds(timeoutMs);
        while (DateTime.UtcNow < deadline)
        {
            try
            {
                if (Clipboard.ContainsText(TextDataFormat.UnicodeText))
                {
                    string value = Clipboard.GetText(TextDataFormat.UnicodeText);
                    if (!String.Equals(value, marker, StringComparison.Ordinal))
                    {
                        Console.WriteLine("OK:" + Encode(value));
                        return 0;
                    }
                }
            }
            catch (ExternalException) { }
            Thread.Sleep(30);
        }

        WriteError("Clipboard marker unchanged after C# Shift+Home and Ctrl+C. Check whether the selection was visible during the pause.");
        return 2;
    }

    private static int Paste(string encoded)
    {
        string value;
        try { value = Encoding.UTF8.GetString(Convert.FromBase64String(encoded)); }
        catch (Exception ex) { WriteError("Invalid input text: " + ex.Message); return 5; }

        if (!SetClipboardText(value))
        {
            WriteError(".NET could not write converted text to the clipboard.");
            return 6;
        }
        try
        {
            SendChord(VK_V);
            Console.WriteLine("OK:" + Encode("PASTE_SENT"));
            return 0;
        }
        catch (Exception ex) { WriteError("Ctrl+V failed: " + ex.Message); return 7; }
    }

    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            if (args.Length == 0 || args[0].Equals("capture", StringComparison.OrdinalIgnoreCase))
            {
                int timeout = 1800;
                int pause = 150;
                if (args.Length > 1) Int32.TryParse(args[1], out timeout);
                if (args.Length > 2) Int32.TryParse(args[2], out pause);
                return Capture(Math.Max(200, Math.Min(timeout, 10000)), Math.Max(0, Math.Min(pause, 10000)));
            }
            if (args[0].Equals("paste", StringComparison.OrdinalIgnoreCase) && args.Length > 1)
                return Paste(args[1]);

            WriteError("Usage: FaEnKeyFix.Native.exe capture [timeout-ms] [selection-pause-ms] | paste <base64-utf8-text>");
            return 1;
        }
        catch (Exception ex) { WriteError(ex.ToString()); return 10; }
    }
}
