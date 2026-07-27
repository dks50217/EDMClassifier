namespace EdmClassifier.Application;

/// <summary>
/// Upload rules, expressed here as a domain concern rather than in the UI.
/// (Kept as a plain guard — FluentValidation would be a dependency for two rules.)
/// </summary>
public static class AudioValidation
{
    public static readonly string[] AllowedExtensions = [".mp3", ".wav"];
    public const long MaxSizeBytes = 50L * 1024 * 1024; // 50 MB

    /// <summary>Returns an error message, or null if the input is valid.</summary>
    public static string? Validate(string fileName, long sizeBytes)
    {
        if (string.IsNullOrWhiteSpace(fileName))
            return "No file provided.";

        var ext = Path.GetExtension(fileName).ToLowerInvariant();
        if (!AllowedExtensions.Contains(ext))
            return $"Unsupported file type '{ext}'. Allowed: {string.Join(", ", AllowedExtensions)}.";

        if (sizeBytes <= 0)
            return "File is empty.";
        if (sizeBytes > MaxSizeBytes)
            return $"File exceeds the {MaxSizeBytes / (1024 * 1024)} MB limit.";

        return null;
    }
}

/// <summary>Raised when an upload fails validation before reaching the model.</summary>
public sealed class AudioValidationException(string message) : Exception(message);
