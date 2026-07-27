using Microsoft.Extensions.DependencyInjection;

namespace EdmClassifier.Application;

public static class DependencyInjection
{
    public static IServiceCollection AddApplication(this IServiceCollection services)
    {
        services.AddScoped<ClassifyAudioHandler>();
        return services;
    }
}
