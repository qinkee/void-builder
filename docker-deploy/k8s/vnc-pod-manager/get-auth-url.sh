#!/bin/bash
# Script to get the authentication URL from HAPPY_PUBLIC_KEY
# This shows what URL will be generated when using the fixed key

# Get the secret key from environment
SECRET_KEY_BASE64="${HAPPY_PUBLIC_KEY:-7BWPz0Cj3IqDBp8JXDgD4SDXrkEb5U2jEeIJUgDBB2k=}"
WEBAPP_URL="${HAPPY_WEBAPP_URL:-https://happy.shadanai.com}"

echo "Secret Key (Base64): $SECRET_KEY_BASE64"
echo "Web App URL: $WEBAPP_URL"
echo ""

# Use Node.js to calculate the public key and URL
node << 'NODE_SCRIPT'
const crypto = require('crypto');
const base64 = require('base64-js');

// Get secret key from environment
const secretKeyBase64 = process.env.SECRET_KEY_BASE64 || '7BWPz0Cj3IqDBp8JXDgD4SDXrkEb5U2jEeIJUgDBB2k=';
const webappUrl = process.env.WEBAPP_URL || 'https://happy.shadanai.com';

// Decode secret key
const secretKey = Buffer.from(secretKeyBase64, 'base64');

// Use tweetnacl to generate keypair
const tweetnacl = require('tweetnacl');
const keypair = tweetnacl.box.keyPair.fromSecretKey(secretKey);

// Encode public key as base64url
const publicKeyBase64 = Buffer.from(keypair.publicKey).toString('base64');
const publicKeyBase64Url = publicKeyBase64
  .replace(/\+/g, '-')
  .replace(/\//g, '_')
  .replace(/=/g, '');

console.log('Public Key (Base64):', publicKeyBase64);
console.log('Public Key (Base64URL):', publicKeyBase64Url);
console.log('');
console.log('=== 完整认证 URL ===');
console.log(`${webappUrl}/terminal/connect#key=${publicKeyBase64Url}`);
NODE_SCRIPT





