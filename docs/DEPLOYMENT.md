# Judge-accessible deployment

The complete local service must remain on loopback. Publish only the fixed-scenario public showcase using the repository Dockerfile:

```sh
docker build -t kiro-aftermath-showcase .
docker run --rm -p 8080:8080 kiro-aftermath-showcase
```

Configure a container host to build from the public GitHub repository, use the Dockerfile and set the service `PORT` (default 8080). The container binds the showcase to `0.0.0.0`. Use an HTTPS URL, resource limits and rate limiting at the hosting layer. No persistent disk, secrets or provider credentials are needed. Do not expose the local gateway or forward `/v1` routes. Check `/healthz`, open the public URL in a private browser, execute all three scenarios, confirm the raw gateway route `/v1/actions/dispatch` returns 404, and retain access throughout judging. The Docker image and cloud URL have not been built/deployed in the authoring sandbox; run the commands on a Docker host before submission.
