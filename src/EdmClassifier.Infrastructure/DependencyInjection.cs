using EdmClassifier.Application;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

namespace EdmClassifier.Infrastructure;

public static class DependencyInjection
{
    public static IServiceCollection AddInfrastructure(
        this IServiceCollection services, IConfiguration configuration)
    {
        var baseUrl = configuration["InferenceService:BaseUrl"]
            ?? throw new InvalidOperationException(
                "InferenceService:BaseUrl is not configured.");

        services.AddHttpClient<IInferenceService, InferenceService>(client =>
        {
            client.BaseAddress = new Uri(baseUrl);
            // Cold-start inference (windowing + CLAP) takes a few seconds.
            client.Timeout = TimeSpan.FromMinutes(2);
        });

        return services;
    }
}
