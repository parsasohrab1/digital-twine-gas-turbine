// Babel plugin: rewrite Vite's `import.meta.env.X` into Jest-compatible
// `process.env.X` so source modules can be imported by unit tests.
// Note: this config is CommonJS on purpose - babel-jest reliably loads .cjs
// configs regardless of the package "type" setting.
const importMetaEnvPlugin = ({ types: t }) => ({
  name: 'transform-import-meta-env',
  visitor: {
    MemberExpression(path) {
      const obj = path.node.object;
      // `import.meta.env` parses as MemberExpression(MetaProperty(import.meta), env)
      if (
        obj &&
        obj.type === 'MetaProperty' &&
        obj.meta &&
        obj.meta.name === 'import' &&
        obj.property &&
        obj.property.name === 'meta' &&
        path.node.property &&
        path.node.property.name === 'env'
      ) {
        // import.meta.env -> process.env
        path.replaceWith(t.identifier('process.env'));
      }
    },
  },
});

module.exports = {
  presets: [
    ['@babel/preset-env', { targets: { node: 'current' } }],
    ['@babel/preset-react', { runtime: 'automatic' }],
  ],
  plugins: [importMetaEnvPlugin],
};
