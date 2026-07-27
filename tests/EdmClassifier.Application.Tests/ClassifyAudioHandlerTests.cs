using EdmClassifier.Application;
using EdmClassifier.Domain;
using Xunit;

namespace EdmClassifier.Application.Tests;

public class ClassifyAudioHandlerTests
{
    private sealed class FakeInference(ClassificationResult? result = null) : IInferenceService
    {
        public bool WasCalled { get; private set; }

        public Task<ClassificationResult> ClassifyAsync(
            Stream audio, string fileName, CancellationToken ct)
        {
            WasCalled = true;
            return Task.FromResult(result ?? Default());
        }

        public Task<ClassificationResult> ClassifyUrlAsync(string url, CancellationToken ct)
        {
            WasCalled = true;
            return Task.FromResult(result ?? Default());
        }

        private static ClassificationResult Default() => ClassificationResult.Create(
            [new GenrePrediction("Trance", 0.7), new GenrePrediction("House", 0.3)]);
    }

    private static MemoryStream Bytes(int n = 1024) => new(new byte[n]);

    [Fact]
    public async Task Valid_upload_returns_result_from_inference()
    {
        var fake = new FakeInference();
        var handler = new ClassifyAudioHandler(fake);

        var result = await handler.HandleAsync(Bytes(), "track.mp3", 1024);

        Assert.True(fake.WasCalled);
        Assert.Equal("Trance", result.Top);
    }

    [Theory]
    [InlineData("track.flac", 1024)]  // unsupported extension
    [InlineData("track.mp3", 0)]      // empty
    [InlineData("track.wav", AudioValidation.MaxSizeBytes + 1)] // too big
    public async Task Invalid_upload_throws_and_skips_inference(string name, long size)
    {
        var fake = new FakeInference();
        var handler = new ClassifyAudioHandler(fake);

        await Assert.ThrowsAsync<AudioValidationException>(
            () => handler.HandleAsync(Bytes(), name, size));
        Assert.False(fake.WasCalled);
    }

    [Fact]
    public async Task Valid_url_returns_result_from_inference()
    {
        var fake = new FakeInference();
        var handler = new ClassifyAudioHandler(fake);

        var result = await handler.HandleUrlAsync("https://youtu.be/abc");

        Assert.True(fake.WasCalled);
        Assert.Equal("Trance", result.Top);
    }

    [Theory]
    [InlineData("not a url")]
    [InlineData("ftp://example.com/song")]  // non-http(s) scheme
    [InlineData("")]
    public async Task Invalid_url_throws_and_skips_inference(string url)
    {
        var fake = new FakeInference();
        var handler = new ClassifyAudioHandler(fake);

        await Assert.ThrowsAsync<AudioValidationException>(() => handler.HandleUrlAsync(url));
        Assert.False(fake.WasCalled);
    }
}
