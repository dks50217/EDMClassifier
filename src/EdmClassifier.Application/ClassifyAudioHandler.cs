using EdmClassifier.Domain;

namespace EdmClassifier.Application;

/// <summary>
/// The use case: validate the upload, hand it to the inference port, return the
/// ranked result. Unit-testable against a fake <see cref="IInferenceService"/>.
/// </summary>
public sealed class ClassifyAudioHandler(IInferenceService inference)
{
    public async Task<ClassificationResult> HandleAsync(
        Stream audio, string fileName, long sizeBytes, CancellationToken ct = default)
    {
        var error = AudioValidation.Validate(fileName, sizeBytes);
        if (error is not null)
            throw new AudioValidationException(error);

        return await inference.ClassifyAsync(audio, fileName, ct);
    }

    public async Task<ClassificationResult> HandleUrlAsync(string url, CancellationToken ct = default)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri) ||
            (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps))
            throw new AudioValidationException("Enter a valid http(s) URL.");

        return await inference.ClassifyUrlAsync(url, ct);
    }
}
