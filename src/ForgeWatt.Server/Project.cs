namespace ForgeWatt.Server;

public static class Project
{
    public static string FindRoot()
    {
        foreach (var start in new[] { Directory.GetCurrentDirectory(), AppContext.BaseDirectory })
        {
            for (var folder = new DirectoryInfo(start); folder is not null; folder = folder.Parent)
            {
                if (File.Exists(Path.Combine(folder.FullName, "site", "data", "plant.json")))
                {
                    return folder.FullName;
                }
            }
        }
        throw new DirectoryNotFoundException("Run this from inside the ForgeWatt folder");
    }
}
