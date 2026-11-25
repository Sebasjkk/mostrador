// Mostrador.exe: abre el programa con el Python que trae la instalacion.
//
//   <carpeta>\Mostrador.exe          este lanzador
//   <carpeta>\python\pythonw.exe     Python oficial embebido
//   <carpeta>\app\Mostrador.pyw      el programa (lo reemplaza el actualizador)
//
// No tiene logica propia: el programa de verdad sigue siendo app\, asi la
// actualizacion automatica no necesita tocar este .exe.
// Se compila con el csc de .NET Framework que trae Windows (ver armar_paquete.ps1).
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("Mostrador")]
[assembly: System.Reflection.AssemblyProduct("Mostrador")]
[assembly: System.Reflection.AssemblyDescription("Gestioná los productos de tu tienda Tiendanube")]

static class Lanzador
{
    [STAThread]
    static int Main(string[] args)
    {
        string raiz = AppDomain.CurrentDomain.BaseDirectory;
        string pythonw = Path.Combine(raiz, "python", "pythonw.exe");
        string script = Path.Combine(raiz, "app", "Mostrador.pyw");
        if (!File.Exists(pythonw) || !File.Exists(script))
        {
            MessageBox.Show("Falta una parte de Mostrador en " + raiz + "\n\nVolvé a instalarlo con Mostrador-Instalador.exe.",
                            "Mostrador", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        var arg = "\"" + script + "\"" + string.Concat(args.Select(a => " \"" + a.Replace("\"", "\\\"") + "\""));
        try
        {
            Process.Start(new ProcessStartInfo(pythonw, arg) { WorkingDirectory = raiz, UseShellExecute = false });
            return 0;
        }
        catch (Exception e)
        {
            MessageBox.Show("No se pudo abrir Mostrador:\n\n" + e.Message, "Mostrador", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
