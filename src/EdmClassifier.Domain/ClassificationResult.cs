namespace EdmClassifier.Domain;

/// <summary>
/// The ranked classification outcome. Encapsulates the "sorted, highest first"
/// invariant — construct via <see cref="Create"/> so callers can't hand in an
/// unordered or empty list.
/// </summary>
public sealed class ClassificationResult
{
    public IReadOnlyList<GenrePrediction> Predictions { get; }

    /// <summary>The highest-scoring label.</summary>
    public string Top => Predictions[0].Label;

    private ClassificationResult(IReadOnlyList<GenrePrediction> predictions) =>
        Predictions = predictions;

    public static ClassificationResult Create(IEnumerable<GenrePrediction> predictions)
    {
        ArgumentNullException.ThrowIfNull(predictions);
        var ordered = predictions.OrderByDescending(p => p.Score).ToArray();
        if (ordered.Length == 0)
            throw new ArgumentException("At least one prediction is required.", nameof(predictions));
        return new ClassificationResult(ordered);
    }
}
