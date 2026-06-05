package services

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"math/big"
	mathrand "math/rand"
	"os"
	"path/filepath"
	"time"

	"github.com/google/uuid"
)

// GenID generates a prefixed random ID like "fn-a3f1b2c4"
func GenID(prefix string) string {
	return fmt.Sprintf("%s-%s", prefix, uuid.New().String()[:8])
}

// ── Encryption ────────────────────────────────────────────────────────────────

var keyFile string

func SetKeyFile(path string) { keyFile = path }

func getOrCreateKey() ([]byte, error) {
	if _, err := os.Stat(keyFile); os.IsNotExist(err) {
		key := make([]byte, 32)
		if _, err := rand.Read(key); err != nil {
			return nil, err
		}
		if err := os.MkdirAll(filepath.Dir(keyFile), 0755); err != nil {
			return nil, err
		}
		if err := os.WriteFile(keyFile, []byte(base64.StdEncoding.EncodeToString(key)), 0600); err != nil {
			return nil, err
		}
		return key, nil
	}
	data, err := os.ReadFile(keyFile)
	if err != nil {
		return nil, err
	}
	return base64.StdEncoding.DecodeString(string(data))
}

func Encrypt(plaintext string) (string, error) {
	key, err := getOrCreateKey()
	if err != nil {
		return "", err
	}
	block, err := aes.NewCipher(key)
	if err != nil {
		return "", err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return "", err
	}
	nonce := make([]byte, gcm.NonceSize())
	if _, err := io.ReadFull(rand.Reader, nonce); err != nil {
		return "", err
	}
	ciphertext := gcm.Seal(nonce, nonce, []byte(plaintext), nil)
	return base64.StdEncoding.EncodeToString(ciphertext), nil
}

func Decrypt(ciphertext string) (string, error) {
	key, err := getOrCreateKey()
	if err != nil {
		return "", err
	}
	data, err := base64.StdEncoding.DecodeString(ciphertext)
	if err != nil {
		return "", err
	}
	block, err := aes.NewCipher(key)
	if err != nil {
		return "", err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return "", err
	}
	nonceSize := gcm.NonceSize()
	if len(data) < nonceSize {
		return "", fmt.Errorf("ciphertext too short")
	}
	plaintext, err := gcm.Open(nil, data[:nonceSize], data[nonceSize:], nil)
	return string(plaintext), err
}

// ── JSON helpers ──────────────────────────────────────────────────────────────

func MarshalJSON(v interface{}) string {
	b, _ := json.Marshal(v)
	return string(b)
}

func UnmarshalJSON(s string, v interface{}) error {
	if s == "" {
		return nil
	}
	return json.Unmarshal([]byte(s), v)
}

// ── Access key generation ─────────────────────────────────────────────────────

const keyChars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
const secretChars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

func GenAccessKeyID() string {
	b := make([]byte, 16)
	for i := range b {
		n, _ := rand.Int(rand.Reader, big.NewInt(int64(len(keyChars))))
		b[i] = keyChars[n.Int64()]
	}
	return "LCIA" + string(b)
}

func GenSecretKey() string {
	b := make([]byte, 40)
	for i := range b {
		n, _ := rand.Int(rand.Reader, big.NewInt(int64(len(secretChars))))
		b[i] = secretChars[n.Int64()]
	}
	return string(b)
}

// ── Port finder ───────────────────────────────────────────────────────────────

func FindPort(usedPorts []int, start int) int {
	used := make(map[int]bool)
	for _, p := range usedPorts {
		used[p] = true
	}
	for p := start; p < start+1000; p++ {
		if !used[p] {
			return p
		}
	}
	return start + mathrand.Intn(1000)
}

// ── Time helpers ──────────────────────────────────────────────────────────────

func Now() time.Time { return time.Now().UTC() }
func NowPtr() *time.Time { t := Now(); return &t }
