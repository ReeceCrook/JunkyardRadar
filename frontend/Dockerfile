# Dev image: runs the Vite dev server with HMR. A production (static build + nginx)
# stage can be added when we deploy.
FROM node:24-slim

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev"]
