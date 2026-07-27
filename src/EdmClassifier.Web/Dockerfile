# Build from the repo root:  docker build -f src/EdmClassifier.Web/Dockerfile .
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src

COPY EdmClassifier.slnx .
COPY src/ src/
RUN dotnet restore src/EdmClassifier.Web/EdmClassifier.Web.csproj
RUN dotnet publish src/EdmClassifier.Web/EdmClassifier.Web.csproj -c Release -o /app --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0
WORKDIR /app
COPY --from=build /app .
EXPOSE 8080
ENV ASPNETCORE_URLS=http://+:8080
ENTRYPOINT ["dotnet", "EdmClassifier.Web.dll"]
