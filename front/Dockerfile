# Front Vue 3 / Vite (développement). Le code est monté depuis l'hôte par
# docker-compose.yml ; node_modules reste dans le conteneur (paquets Linux).
FROM node:22-slim

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173", "--strictPort"]
