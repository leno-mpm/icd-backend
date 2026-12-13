using Icd.Api.Data;
using Microsoft.EntityFrameworkCore;

var builder = WebApplication.CreateBuilder(args);

// Add services to the container.

builder.Services.AddControllers();
// Learn more about configuring OpenAPI at https://aka.ms/aspnet/openapi
builder.Services.AddOpenApi();

var connectionString = builder.Configuration.GetConnectionString("Default")
    ?? throw new InvalidOperationException("Falta ConnectionStrings:Default (ver appsettings.Development.json o la variable de entorno ConnectionStrings__Default).");

builder.Services.AddDbContext<IcdDbContext>(options =>
    options.UseNpgsql(connectionString).UseSnakeCaseNamingConvention());

// El proyecto es publico (sin login, decision tomada con el usuario) — el
// frontend Angular (localhost:4200 en dev) llama directo a esta API.
const string CorsFrontend = "FrontendDev";
builder.Services.AddCors(options => options.AddPolicy(CorsFrontend, policy =>
    policy.WithOrigins("http://localhost:4200").AllowAnyHeader().AllowAnyMethod()));

var app = builder.Build();

// Aplica migraciones pendientes al iniciar — conveniente para
// docker-compose (no hay un paso separado de "migrate" todavia). Revisar
// si esto debe quitarse una vez haya un entorno compartido/productivo real.
using (var scope = app.Services.CreateScope())
{
    scope.ServiceProvider.GetRequiredService<IcdDbContext>().Database.Migrate();
}

// Configure the HTTP request pipeline.
if (app.Environment.IsDevelopment())
{
    app.MapOpenApi();
}

app.UseHttpsRedirection();

app.UseCors(CorsFrontend);

app.UseAuthorization();

app.MapControllers();

app.Run();
