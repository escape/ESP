FROM node:20-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY package.json .
RUN npm install --omit=dev

COPY observatory_app.js .

RUN useradd --create-home --uid 10001 esp
USER esp

EXPOSE 5173

CMD ["node", "observatory_app.js"]
