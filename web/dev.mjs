import { createDevServer, DEV_HOST, DEV_PORT } from "./server.mjs";

const server = createDevServer();
server.listen(DEV_PORT, DEV_HOST, () => {
  console.log(`Product explorer at http://${DEV_HOST}:${DEV_PORT}/product-explorer`);
});
