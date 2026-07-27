using EdmClassifier.Domain;
using Xunit;

namespace EdmClassifier.Domain.Tests;

public class ClassificationResultTests
{
    [Fact]
    public void Create_orders_predictions_highest_first()
    {
        var result = ClassificationResult.Create(
        [
            new GenrePrediction("House", 0.2),
            new GenrePrediction("Trance", 0.6),
            new GenrePrediction("Techno", 0.2),
        ]);

        Assert.Equal("Trance", result.Top);
        Assert.Equal(0.6, result.Predictions[0].Score);
        Assert.True(result.Predictions[0].Score >= result.Predictions[1].Score);
    }

    [Fact]
    public void Create_rejects_empty()
    {
        Assert.Throws<ArgumentException>(() =>
            ClassificationResult.Create(Array.Empty<GenrePrediction>()));
    }
}
