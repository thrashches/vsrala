FROM node:22-alpine AS build

WORKDIR /app
COPY frontend/app/package.json frontend/app/package-lock.json ./
RUN npm ci
COPY frontend/app/ ./
COPY CHANGELOG.md ./CHANGELOG.md
RUN npm run build

FROM alpine:3.20
RUN apk add --no-cache bash
COPY --from=build /app/dist /opt/spa
COPY frontend/landing /opt/landing
COPY frontend/docker-publish.sh /docker-publish.sh
RUN chmod +x /docker-publish.sh
CMD ["/docker-publish.sh"]
