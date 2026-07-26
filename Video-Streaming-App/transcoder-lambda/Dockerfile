FROM public.ecr.aws/lambda/nodejs:20

COPY package.json ./
RUN npm install --omit=dev

COPY index.mjs ./
COPY lib ./lib

CMD ["index.handler"]
