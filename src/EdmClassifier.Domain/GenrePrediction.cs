namespace EdmClassifier.Domain;

/// <summary>A single genre label with its confidence score (0–1).</summary>
public sealed record GenrePrediction(string Label, double Score);
