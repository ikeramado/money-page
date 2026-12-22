# Money page

A static page built from a snapshot of the data, with the date of the snapshot on it. The image fetches the data, builds the page and writes it to a folder.

## Run the image

```
mkdir -p site
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/site:/out" ghcr.io/<owner>/<repo>:latest
```

Serve the folder:

```
python -m http.server -d site
```

## Run the tests

```
python -m unittest
```

## One-time setup

1. Make the repo public.
2. Set the Pages source to GitHub Actions (Settings, Pages).
3. After the first build, make the `ghcr.io` package public (the package's settings on GitHub, Change visibility), so `docker run` works for anyone.
