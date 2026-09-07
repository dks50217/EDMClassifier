using System.Net.Http.Json;
using System.Text.Json.Serialization;
using EdmClassifier.Application;
using EdmClassifier.Domain;

namespace EdmClassifier.Infrastructure;

/// <summary>
/// Typed HttpClient adapter to the Python CLAP service. Everything transport-
/// specific (multipart, JSON shape) stays inside this class.
/// </summary>
public sealed class InferenceService(HttpClient http) : IInferenceService
{
    public async Task<ClassificationResult> ClassifyAsync(
        Stream audio, string fileName, CancellationToken ct)
    {
        using var form = new MultipartFormDataContent();
        using var content = new StreamContent(audio);
        form.Add(content, "file", fileName);
        return await PostAsync("/classify", form, ct);
    }

    public async Task<ClassificationResult> ClassifyUrlAsync(string url, CancellationToken ct)
    {
        using var form = new MultipartFormDataContent { { new StringContent(url), "url" } };
        return await PostAsync("/classify-url", form, ct);
    }

    private async Task<ClassificationResult> PostAsync(
        string endpoint, HttpContent form, CancellationToken ct)
    {
        HttpResponseMessage response;
        try
        {
            response = await http.PostAsync(endpoint, form, ct);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
        {
            throw new InferenceException($"Inference service unreachable: {e.Message}");
        }

        // The URL endpoint ships disabled and answers 404 until ENABLE_URL_CLASSIFY
        // is set, so translate that into something a user can act on.
        if (response.StatusCode == System.Net.HttpStatusCode.NotFound
            && endpoint == "/classify-url")
        {
            throw new InferenceException(
                "Classifying from a link is disabled on this server. "
                + "Upload a file instead, or set ENABLE_URL_CLASSIFY=1 on the inference service.");
        }

        if (!response.IsSuccessStatusCode)
        {
            var body = await response.Content.ReadAsStringAsync(ct);
            throw new InferenceException(
                $"Inference service returned {(int)response.StatusCode}: {body}");
        }

        var dto = await response.Content.ReadFromJsonAsync<ClassifyResponse>(ct);
        if (dto?.Predictions is null or { Count: 0 })
            throw new InferenceException("Inference service returned an empty result.");

        return ClassificationResult.Create(
            dto.Predictions.Select(p => new GenrePrediction(p.Label, p.Score)));
    }

    private sealed record ClassifyResponse(
        [property: JsonPropertyName("top")] string Top,
        [property: JsonPropertyName("predictions")] IReadOnlyList<Prediction> Predictions);

    private sealed record Prediction(
        [property: JsonPropertyName("label")] string Label,
        [property: JsonPropertyName("score")] double Score);
}
