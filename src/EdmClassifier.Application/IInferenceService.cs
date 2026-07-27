using EdmClassifier.Domain;

namespace EdmClassifier.Application;

/// <summary>
/// Port to the classification model. The transport (HTTP, Python, …) lives in
/// Infrastructure — the inner layers only know this abstraction.
/// </summary>
public interface IInferenceService
{
    Task<ClassificationResult> ClassifyAsync(Stream audio, string fileName, CancellationToken ct);

    /// <summary>Classify audio the service downloads itself from a media URL (e.g. YouTube).</summary>
    Task<ClassificationResult> ClassifyUrlAsync(string url, CancellationToken ct);
}

/// <summary>Raised when the inference service is unreachable or returns an error.</summary>
public sealed class InferenceException(string message) : Exception(message);
