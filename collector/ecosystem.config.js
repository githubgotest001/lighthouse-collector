require("dotenv").config();

module.exports = {
  apps: [
    {
      name: "lighthouse-collector",
      script: "./dist/index.js",
      cwd: "./",
      interpreter: "node",
      watch: false,
      autorestart: true,
      max_restarts: 10,
      min_uptime: "10s",
      restart_delay: 4000,
      env: {
        NODE_ENV: "production",
        API_BASE_URL: process.env.API_BASE_URL || "http://localhost:8000",
        API_KEY: process.env.API_KEY || "your-secret-api-key-change-in-production",
        CLIENT_ID: process.env.CLIENT_ID,
        CLIENT_NAME: process.env.CLIENT_NAME || "Singapore-Collector-01",
        CLIENT_REGION: process.env.CLIENT_REGION || "Singapore",
        HEARTBEAT_INTERVAL: process.env.HEARTBEAT_INTERVAL || "30000",
        TASK_POLL_INTERVAL: process.env.TASK_POLL_INTERVAL || "60000",
        MAX_CONCURRENT_TASKS: process.env.MAX_CONCURRENT_TASKS || "3",
      },
      error_file: "./logs/pm2-error.log",
      out_file: "./logs/pm2-out.log",
      log_file: "./logs/pm2-combined.log",
      time: true,
    },
  ],
};