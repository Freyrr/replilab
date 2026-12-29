FROM node:24.24.0-alpine AS source
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY . .

FROM source AS check
CMD ["npm", "run", "check"]

FROM source AS build
RUN npm run build

FROM nginx:1.30.9-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
