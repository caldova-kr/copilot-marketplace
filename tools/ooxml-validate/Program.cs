using DocumentFormat.OpenXml;
using DocumentFormat.OpenXml.Packaging;
using DocumentFormat.OpenXml.Validation;

// Validates Office files with the Open XML SDK, the same schema rules PowerPoint uses
// before it offers to "repair" a file.
string[] extensions = [".pptx", ".docx", ".xlsx"];
List<string> files;
try
{
    files = args
        .SelectMany(arg => Directory.Exists(arg)
            ? Directory.EnumerateFiles(arg, "*.*", SearchOption.AllDirectories)
                .Where(file => extensions.Contains(Path.GetExtension(file).ToLowerInvariant()))
            : [arg])
        // ~$name.pptx is the lock file Office writes while the document is open, not a document;
        // shell globs pass it in as an explicit argument too.
        .Where(file => !Path.GetFileName(file).StartsWith("~$"))
        .Order()
        .ToList();
}
catch (Exception error) when (error is UnauthorizedAccessException or IOException)
{
    Console.Error.WriteLine($"FAIL 파일 목록을 읽지 못했습니다: {error.Message}");
    return 1;
}

if (files.Count == 0)
{
    Console.Error.WriteLine("usage: ooxml-validate <file-or-folder>...  (검증할 .pptx/.docx/.xlsx가 없습니다)");
    return 2;
}

var validator = new OpenXmlValidator(FileFormatVersions.Microsoft365);
var failed = 0;
foreach (var file in files)
{
    try
    {
        using OpenXmlPackage package = Path.GetExtension(file).ToLowerInvariant() switch
        {
            ".pptx" => PresentationDocument.Open(file, false),
            ".docx" => WordprocessingDocument.Open(file, false),
            ".xlsx" => SpreadsheetDocument.Open(file, false),
            var other => throw new NotSupportedException($"지원하지 않는 형식: {other}"),
        };
        var errors = validator.Validate(package).ToList();
        if (errors.Count == 0)
        {
            Console.WriteLine($"OK   {file}");
            continue;
        }
        failed++;
        foreach (var error in errors)
        {
            Console.WriteLine($"FAIL {file} {error.Part?.Uri} {error.Path?.XPath}: {error.Description}");
        }
    }
    catch (Exception error)
    {
        // A broken package can fail in many ways (FileFormatException, a missing part, bad XML);
        // each one fails only that file so the remaining files are still validated.
        failed++;
        Console.WriteLine($"FAIL {file}: {error.Message}");
    }
}

Console.WriteLine($"{files.Count}개 중 {failed}개 실패");
return failed == 0 ? 0 : 1;
