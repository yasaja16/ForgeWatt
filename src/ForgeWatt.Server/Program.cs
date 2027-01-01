using ForgeWatt.Engine;
using ForgeWatt.Server;
using Microsoft.Extensions.FileProviders;

var root = Project.FindRoot();
var site = Path.Combine(root, "site");
var windows = new[] { "autumn", "winter" };
var service = new Service(
    File.ReadAllText(Path.Combine(site, "data", "plant.json")),
    windows.Select(name => File.ReadAllText(Path.Combine(site, "data", $"model-{name}.json"))));

if (args.Contains("--export"))
{
    foreach (var window in windows)
    {
        var target = Path.Combine(site, "data", $"results-{window}.json");
        File.WriteAllText(target, Exporter.Build(service, window));
        Console.WriteLine($"Saved {Path.GetRelativePath(root, target)}");
    }
    return;
}

var builder = WebApplication.CreateBuilder(new WebApplicationOptions { Args = args, ContentRootPath = root });
builder.Logging.SetMinimumLevel(LogLevel.Warning);
if (string.IsNullOrEmpty(builder.Configuration["urls"]))
{
    builder.WebHost.UseUrls("http://localhost:5080");
}

var app = builder.Build();
app.Use(async (context, next) =>
{
    context.Response.Headers.XContentTypeOptions = "nosniff";
    context.Response.Headers.ContentSecurityPolicy = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'";
    try
    {
        await next();
    }
    catch (ArgumentException error) when (!context.Response.HasStarted)
    {
        context.Response.StatusCode = StatusCodes.Status400BadRequest;
        await context.Response.WriteAsJsonAsync(new { error = error.Message });
    }
});

var files = new PhysicalFileProvider(site);
app.UseDefaultFiles(new DefaultFilesOptions { FileProvider = files });
app.UseStaticFiles(new StaticFileOptions { FileProvider = files });

app.MapGet("/api/health", () => Results.Json(new { status = "ok" }));
app.MapGet("/api/simulate/{window}/{strategy}", (string window, string strategy) =>
    Results.Text(service.Simulate(window, strategy), "application/json"));
app.MapGet("/api/forecast/{window}/{time:int}", (string window, int time) =>
    Results.Json(new { window, time, kwh = service.Forecast(window, time).Select(value => Math.Round(value, 2)) }));

app.Lifetime.ApplicationStarted.Register(() => Console.WriteLine($"Dashboard ready at {string.Join(", ", app.Urls)}"));
app.Run();
