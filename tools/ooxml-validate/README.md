# ooxml-validate

Open XML SDK로 `.pptx`, `.docx`, `.xlsx`를 검증합니다. PowerPoint에서 "복구"가 필요한 파일을 배포 전에 찾는 용도입니다. 플러그인이 Office 파일을 만든다면 CI에서 샘플 파일을 만들어 이 도구로 검사합니다.

.NET 8 SDK 이상이 필요합니다. Windows PowerShell과 macOS zsh에서 같은 명령을 씁니다.

```sh
dotnet run --project tools/ooxml-validate -- out/samples
```

파일이나 폴더를 여러 개 넘길 수 있습니다. 모든 파일이 통과하면 종료 코드 0, 하나라도 실패하면 1, 검증할 파일이 없으면 2를 반환합니다.
