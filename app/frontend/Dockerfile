# ===== STEP 1: build the files =====
FROM node:20-slim AS build
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

# ===== STEP 2: serve the files =====
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html