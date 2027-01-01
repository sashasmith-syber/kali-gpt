FROM node:22-alpine

# Set working directory
WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies cleanly from lockfile without running untrusted lifecycle scripts
RUN npm ci --ignore-scripts

# Copy application code owned by built-in non-root node user
COPY --chown=node:node . .

# Run as unprivileged user
USER node

# Expose port (Vite default)
EXPOSE 5173

# Start preview/dev server
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
