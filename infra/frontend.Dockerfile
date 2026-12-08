FROM node:22-bookworm-slim
WORKDIR /app/frontend
COPY frontend/package*.json ./
COPY frontend/apps/admin/package.json apps/admin/
COPY frontend/apps/portal/package.json apps/portal/
COPY frontend/packages/ui/package.json packages/ui/
RUN npm ci
COPY frontend/ ./
EXPOSE 5173 5174
CMD ["npm", "run", "dev"]
