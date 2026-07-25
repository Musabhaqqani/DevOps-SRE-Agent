import express from 'express'
import dotenv from "dotenv";
dotenv.config();

import cors from 'cors'
import path from 'path'
import { fileURLToPath } from 'url';
import authorizeRoute from './routes/authorizeRoute.js';
import stressTestRoute from './routes/stressTestRoute.js';
import { recoverOrphanedJobs } from './recoverOrphanedJobs.js';
import { neon } from '@neondatabase/serverless';
import { logger } from './logger.js';

import transcodeWorker from './worker.js';

const app = express();

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const client = neon(process.env.DATABASE_URL)

app.use(cors({origin: ['http://localhost:3000', 'http://localhost:5173'], credentials: true}))
app.use(express.json())
app.use(express.urlencoded({extended: true}))
// Have to write a middleware for access-control-allow-origin, jwt assertion, content-type, origin and accept

app.use('/api/v1', authorizeRoute);
app.use('/api/v1', stressTestRoute);

// Catches errors thrown/rejected inside route handlers (e.g. uploadRoute.js's
// handleUpload reading req.file.path when no file was attached) that would
// otherwise reach Express's default handler and never get logged anywhere
// structured.
app.use((err, req, res, next) => {
    logger.error(`Unhandled error on ${req.method} ${req.originalUrl}: ${err.message}`, {
        trace: err.stack,
    });
    if (res.headersSent) {
        return next(err);
    }
    res.status(500).json({ error: 'Internal server error' });
});

app.listen(8000, async() => {
    logger.info('Server is listening at 8000');
    await recoverOrphanedJobs(client);
})